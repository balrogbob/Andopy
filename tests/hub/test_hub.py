"""Tests the hub (andopy_gui.hub) as it is on a PC, with a headset that isn't there: walking up to a portal, through it
into a world that's a program of its own, and back; worlds that go wrong; and one that's put there meanwhile.

    xvfb-run -a -s "-screen 0 1280x800x24" python tests/hub/test_hub.py [test names]      # exits nonzero on failure
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SHOTS = os.environ.get("ANDOPY_TEST_SHOTS")
KEPT = tempfile.mkdtemp(prefix="andopy-hub-")
os.environ.update(XDG_CONFIG_HOME=os.path.join(KEPT, "config"), HOME=KEPT, ANDOPY_VR="pretend")
sys.path.insert(0, os.path.join(ROOT, "pc"))

import andopy_pc  # noqa: E402

andopy_pc.setup()

import numpy as np  # noqa: E402
from andopy_gui import carried, gl, hub, scene, vr  # noqa: E402
from andopy_gui.hub import alone, arcade, assistant, bench, desk, house, lights, tv, upright, worlds  # noqa: E402

sys.path.insert(0, HERE)
import holes  # noqa: E402
from procibattle import clay  # noqa: E402
from procibattle.hifi import people  # noqa: E402

failures = []

CUBE = '''"""Cube: a cube that turns, for the hub's tests."""
from andopy_gui import gl, imgui, scene, vr
view = gl.window("cube")
ui, cam, mesh = imgui.Renderer(view), scene.Camera((0, 0, 3), (0, 0, 0)), scene.Mesh.cube(1.0)
print("a cube", vr.wanted())


def draw(f):
    scene.clear((0.2, 0.4, 0.3, 1))
    ui.new_frame(f)
    ui.render()
    draw.n = getattr(draw, "n", 0) + 1
    return draw.n < %d


gl.run(view, draw)
'''
WALK = '''"""Walk: a field to walk about in, for the hub's tests: it turns round, and walks back through its portal."""
import os
import numpy as np
from andopy_gui import afoot, gl, imgui, scene, vr
view = gl.window("walk")
ui, cam, mesh = imgui.Renderer(view), scene.Camera((0, 1.6, 0), (0, 1.6, 1)), scene.Mesh.cube(1.0)
feet, here = afoot.Feet(view, lambda: []), {"p": np.zeros(3), "n": 0}
print("a picture:", os.path.isfile(os.environ.get("ANDOPY_HUB_PICTURE", "")), "a headset:", bool(vr.wanted()))


def draw(f):
    here["n"] += 1
    m, p = feet.way.matrix, here["p"]
    d = np.array((0.0, 0.0, 1.0)) if m is None or here["n"] < 40 else (m[:3, 3] - m[:3, 2] - p) * (1, 0, 1)
    d /= max(1e-6, np.linalg.norm(d))
    at = feet.step(1 / 60, p, d, d * 3.0 * (here["n"] >= 40), False, lambda q: 0.0)
    here["p"] = p + d * 0.05 * (here["n"] >= 40) if at is None else at
    eye = here["p"] + (0, 1.6, 0)
    cam.position, cam.target = tuple(eye), tuple(eye + d)
    scene.clear((0.4, 0.6, 0.8, 1))
    feet.way.draw(cam, f)
    ui.new_frame(f)
    ui.render()
    if feet.way.gone and not here.get("told"):
        here["told"] = print("through it", flush=True) or True
    if here["n"] > 1500:
        print("it never went", flush=True)
    return here["n"] < 1500


gl.run(view, draw)
'''
ECHO = '''"""Echo: a colour for the way the stick goes, and it says what's pressed, for the hub's tests."""
from andopy_gui import gamepad, gl, rumble, scene
view = gl.window("echo")
was = set()


def draw(f):
    global was
    s = gamepad.layer(view).state
    scene.clear((0.5 + 0.5 * s.axes["lx"], 0.5 + 0.5 * s.axes["ly"], 0.25, 1))
    for b in sorted(s.buttons - was):
        print("pressed", b, flush=True)
        rumble.play("tap")
    was = set(s.buttons)
    if "b" in was:
        raise SystemExit(1 / 0)


gl.run(view, draw)
'''
BAD = '"""Bad: it goes wrong."""\nfrom andopy_gui import gl\nview = gl.window("bad")\ngl.run(view, lambda f: 1 / 0)\n'
LOBBY = '''"""Table: a game with a lobby, for the hub's tests: two who find each other, and what they say."""
import sys
import time
from andopy_gui import friends, gl, imgui, net, scene
view = gl.window("table")
ui, lobby, here = imgui.Renderer(view), net.Lobby("andopy-hub-test-table", "Table", 4), {"state": "title", "t": 0.0}
until = time.time() + 60


def tell(*what):
    with open(sys.argv[1] if len(sys.argv) > 1 else __file__ + ".went", "a") as f:
        print(*what, file=f)


def draw(f):
    room = lobby.room
    if here["state"] == "title" and friends.wanted(lobby):
        here["state"] = "lobby"
        tell("to the lobby, for", *friends.here())
        friends.say("I am at the table")
    scene.clear((0.2, 0.3, 0.4, 1))
    ui.new_frame(f)
    if here["state"] == "lobby":
        lobby.draw(f)
    ui.render()
    if room is not None and room.state == "open" and len(room.people) == 2:
        if not here["t"]:
            tell("together", room.hosting, sorted(q.name for q in room.people.values()))
        here["t"] += f.dt
    for words, _ in friends.link().said:
        if words not in here:
            here[words] = tell("heard", words)
    return here["t"] < 4.0 and time.time() < until


gl.run(view, draw)
lobby.leave()
'''
TALK = '"""Talk: it only says something."""\nprint("hello from a world")\n'


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


class Visit:
    """A hub with a player in it: until(when) goes on till then; step() is called each frame. most: seconds of the hub's
    own time, which goes slower than a clock where few frames are drawn."""

    def __init__(self, files, vr_=True):
        self.folder = tempfile.mkdtemp(prefix="andopy-worlds-")
        for name, text in files.items():
            with open(os.path.join(self.folder, name + ".py"), "w") as f:
                f.write(text)
        os.environ["ANDOPY_VR"] = "pretend" if vr_ else ""
        vr.settings()["inside"] = True
        self.view = gl.window("hub")
        self.view._vr_tried = True
        self.heads, self.time = [], 0.0
        self.hub = hub.Hub(self.view, worlds.Shelf(self.folder, fill=False), self.head)
        if vr_:
            vr.start(self.view, self.head(), canvas=(960, 600), scale=1.2)

    def head(self):
        self.heads.append(vr.Pretend(size=(480, 480)))
        return self.heads[-1]

    def until(self, when, most=60.0, what="", step=None):
        until, end = self.time + most, time.perf_counter() + max(60.0, most * 6)

        def draw(f):
            self.time += min(f.dt, 0.05)
            if step is not None:
                step(f)
            keep = self.hub.frame(f)
            return keep and not when() and self.time < until and time.perf_counter() < end
        gl.run(self.view, draw)
        check(what or "it came to that", when(), (self.hub.mode, self.hub.run and self.hub.run.said))

    def shot(self, name):
        if SHOTS and vr.stage(self.view) is not None:
            os.makedirs(SHOTS, exist_ok=True)
            self.view._vr.step(self.hub.frame, os.path.join(SHOTS, name + ".png"))

    def flat(self, name):
        """A picture of the window."""
        if SHOTS:
            os.environ.update(ANDOPY_FRAMES="6", ANDOPY_SCREENSHOT=os.path.join(SHOTS, name + ".png"))
            gl.run(self.view, self.hub.frame)
            del os.environ["ANDOPY_FRAMES"], os.environ["ANDOPY_SCREENSHOT"]

    def before(self, name, far=1.6):
        """Stands before a world's portal, looking at it."""
        h = self.hub
        n = [w.name for w in h.shelf.worlds].index(name)
        m = h.house.arches[n].matrix
        p = m[:3, 3] + m[:3, 2] * far
        h.at, h._was = (float(p[0]), float(p[2])), None
        h.yaw = math.degrees(math.atan2(-m[0, 2], -m[2, 2]))

    def close(self):
        self.hub.close()
        vr.stop(self.view)
        self.view.master.destroy()
        shutil.rmtree(self.folder, ignore_errors=True)


def test_seen_before():
    """An example game's portal shows it before it's ever been played; and then it's what was seen last."""
    from procibattle import pngio
    folder = tempfile.mkdtemp(prefix="andopy-views-")
    shelf = worlds.Shelf(folder)
    bare = [w.name for w in shelf.worlds if not os.path.exists(w.seen())]
    check("they all have a picture (hub/views)", len(shelf.worlds) > 30 and not bare, bare)
    left = {f[:-4] for f in os.listdir(worlds.VIEWS)} - {w.name for w in shelf.worlds}
    check("and there are no others", not left, left)
    v = Visit({}, vr_=False)
    v.hub.shelf = shelf
    v.until(lambda: v.hub.mode == "house" and v.hub.shut == 0 and len(v.hub.place.worlds) > 30, what="the house is up")
    v.before("bramblecombe_farm", 3.0)
    v.flat("hub_seen_before")
    w = next(w for w in shelf.worlds if w.name == "bramblecombe_farm")
    (file, _), tex = v.hub.place.pictures[w.name]
    check("it's on the portal", tex is not None and file != w.picture, file)
    pngio.write_png(w.picture, np.full((200, 320, 3), 200, np.uint8))
    v.hub.place.look_at(w)
    check("till there's a newer one", v.hub.place.pictures[w.name][0][0] == w.picture, v.hub.place.pictures[w.name])
    w.own = True
    os.remove(w.picture)
    v.hub.place.look_at(w)
    check("what's been changed looks like nothing yet", v.hub.place.pictures[w.name] == (None, None))
    v.close()
    shutil.rmtree(folder, ignore_errors=True)


def test_there_and_back():
    v = Visit({"cube": CUBE % 150, "talk": TALK})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    check("no worlds but these", [w.name for w in h.shelf.worlds] == ["cube", "talk"], h.shelf.worlds)
    v.shot("hub_hall")
    v.before("cube")
    v.until(lambda: h._nearest()[1] > 0.2, 5, "a portal wakes up")
    v.shot("hub_portal")
    walk = lambda f: setattr(v.heads[-1], "stick", {0: (0.0, 1.0), 1: (0.0, 0.0)})  # noqa: E731
    v.until(lambda: h.mode == "going", 10, "through it", walk)
    v.heads[-1].stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
    n = len(v.heads)
    shots = []

    def look(f):
        if h.mode == "going" and h.time - h._since > 0.8 and not shots:
            shots.append(1)
    v.until(lambda: bool(shots), 20, "on its way", look)
    v.shot("hub_between")
    v.until(lambda: h.mode == "away", 40, "the world has the headset")
    check("the hub has let go of it", vr.stage(v.view) is None)
    v.until(lambda: h.mode == "house", 60, "and back")
    check("the headset is the hub's again", vr.stage(v.view) is not None and len(v.heads) == n + 1)
    check("nothing's wrong", h.report is None and h.run is None, h.report)
    q = np.linalg.inv(h.house.arches[0].matrix) @ (h.at[0], 0, h.at[1], 1)
    check("before the portal, facing out", 0.8 < q[2] < 2 and abs(q[0]) < 0.1, q)
    v.until(lambda: h.shut == 0, 10, "the eyes open")
    v.close()


UNDER = """'Underhum: rooms that have no end.'
import json, os
from andopy_gui import gl, imgui, wayback
view = gl.window("under")
ui, n = imgui.Renderer(view), [0]
def draw(f):
    n[0] += 1
    ui.new_frame(f)
    ui.render()
    if n[0] == 30:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "began.json"), "w") as out:
            json.dump(os.environ.get("ANDOPY_START"), out)
        who = {"people": "robot", "parts": "", "role": "engineer", "looks": 3}
        wayback.land(view, "fun", who) if os.path.exists("%s") else wayback.leave(view)
    return n[0] < 400
gl.run(view, draw)
"""


def test_the_playrooms():
    """The fun hall's own portal goes to the backrooms, by the playrooms; and their slide lets you out there, as who
    you were in them, till you're yourself again before the mirror."""
    import json
    slide = os.path.join(tempfile.mkdtemp(prefix="andopy-slide-"), "down")
    vr.keep(avatar=None, myself=None)
    v = Visit({"underhum": UNDER % slide.replace("\\", "/")})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    began = os.path.join(v.folder, "began.json")
    house = hub.house.BELOW
    check("a portal of its own", h.ways["fun"] is not None and h.ways["fun"].title == "The playrooms" and
          h.ways["fun"].env == {"ANDOPY_START": "funrooms"}, h.ways)

    def before():
        p = house.at + house.matrix[:3, 2] * 1.5
        h.fun.enter((p[0], 0.0, p[2]), v.view)
        h.at, h._was, h.yaw = (float(p[0]), float(p[2])), None, -90.0

    def through(what):
        before()
        v.until(lambda: h.mode == "going", 20, what,
                lambda f: setattr(v.heads[-1], "stick", {0: (0.0, 1.0), 1: (0.0, 0.0)}))
        v.heads[-1].stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
        v.until(lambda: h.mode == "house", 90, "and back")

    def there():
        q = np.linalg.inv(house.matrix) @ (h.at[0], 0.0, h.at[1], 1.0)
        return h.fun.on and 0.8 < q[2] < 2.0 and abs(q[0]) < 0.3
    before()
    count = []
    v.until(lambda: len(count) > 4, 30, "", count.append)
    check("not without a step", h.mode == "house", h.mode)
    v.shot("hub_playrooms")
    through("through it")
    with open(began) as f:
        check("in by the playrooms", json.load(f) == "funrooms")
    check("left by the portal there: where one went in", there() and h._came is None, (h.at, h.fun.on))
    check("and nobody else", h.me.myself is None and h.me.now["people"] == "human", h.me.now)
    with open(slide, "w"):
        pass
    through("through it again")
    check("the slide lets one out in the hall", there() and h._came is not None, (h.at, h.fun.on))
    check("as who one was in there", h.me.now == {"people": "robot", "parts": "", "role": "engineer", "looks": 3},
          h.me.now)
    v.until(lambda: vr.settings().get("avatar") == h.me.now, 90, "their hands are one's own",
            lambda f: h.me._ready(.05))
    check("one's own self is kept", h.me.myself["people"] == "human", h.me.myself)
    h.me.back()
    check("oneself again", h.me.now["people"] == "human" and h.me.myself is None, h.me.now)
    # from the gallery's portal to the same world, it lets one out there too; and it began at its beginning
    h.fun.leave()
    v.before("underhum")
    v.until(lambda: h.mode == "going", 20, "in from the gallery",
            lambda f: setattr(v.heads[-1], "stick", {0: (0.0, 1.0), 1: (0.0, 0.0)}))
    v.heads[-1].stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
    v.until(lambda: h.mode == "house", 90, "and back")
    with open(began) as f:
        check("by the front door", json.load(f) is None)
    check("the hall, from there too", there(), h.at)
    vr.keep(avatar=None, myself=None)
    v.close()


def _down_the_slide(inside):
    """The backrooms played by themselves, with no hub about: the slide in the playrooms goes on as the hub, in the same
    window, and one's still who one was; and that it's left is no matter to what was saved."""
    import json

    from andopy_gui import imgui
    from andopy_gui.maker import backrooms_play, project
    vr.keep(avatar=None, myself=None)
    ws = tempfile.mkdtemp(prefix="andopy-down-")
    was, os.environ["ANDOPY_WORKSPACE"] = os.environ.get("ANDOPY_WORKSPACE"), ws
    who, seen = {"people": "robot", "parts": "", "role": "engineer", "looks": 3}, {}
    p = project.new(os.path.join(ws, "below"), preset="underhum")
    project.backrooms_settings(p.data)["who"] = who
    p.save()
    os.environ["ANDOPY_VR"] = "pretend" if inside else ""
    view = gl.window("Down the slide", size=(640, 480))
    view._vr_tried = True
    if inside:
        vr.start(view, vr.Pretend(size=(480, 480)), canvas=(960, 600), scale=1.2)
    game = backrooms_play.Wanders(p, view, imgui.Renderer(view))
    game.arrive("funrooms")
    t0 = time.time()

    def draw(f):
        on = game.frame(f)
        if game.state == "play" and game.run.state == "in" and game.dim < 0.1:
            seen["rooms"] = game.run.level.name
            game.run.slide()
        h = game.hall
        if h is not None and h.mode == "house" and h.shut == 0:
            seen["at"] = h.fun.on, math.dist(h.at, house.BELOW.at[[0, 2]])
            seen["me"], seen["report"], s = dict(h.me.now), h.report, vr.stage(view)
            if s is not None:
                seen["stage"] = h.stage is s, s.world.on, s.world.kind, s.holds, s.belt, s.strip
            return False
        return on and time.time() - t0 < 240
    try:
        gl.run(view, draw)
        game.save()
        game.save()
        check("it began in the playrooms", seen.get("rooms") == "playrooms", (seen, game.state))
        check("the slide ends in the fun hall", seen.get("at", (False, 9))[0] and seen["at"][1] < 2.0, seen)
        check("as who one was", seen.get("me") == who and seen.get("report") is None, seen)
        check("and the headset's the hub's",
              not inside or seen.get("stage") == (True, True, "inside", None, None, 0), seen)
        check("the wander's kept, by the slide", json.dumps(game.snapshot()).count("playrooms") > 0)
    finally:
        vr.keep(avatar=None, myself=None)
        if was is None:
            del os.environ["ANDOPY_WORKSPACE"]
        else:
            os.environ["ANDOPY_WORKSPACE"] = was


LANDS = """import json, os
from andopy_gui import gl, scene, wayback
view = gl.window("lands")
n = [0]
def draw(f):
    scene.clear((0.2, 0.4, 0.5, 1))
    n[0] += 1
    if n[0] == 30:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "began.json"), "w") as out:
            json.dump([os.environ.get("ANDOPY_START"), os.environ.get("ANDOPY_HOMES")], out)
        wayback.land(view, "%s", None, by="arch")
    return n[0] < 400
gl.run(view, draw)
"""


def test_the_other_ways():
    """The poolrooms' arch, in a corner of the fun hall's top floor, and the one to your own home, in the round room:
    each goes there, and its own arch in there leads back to it."""
    import json
    v = Visit({"underhum": LANDS % "pools", "your_home": LANDS % "home"})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    check("home isn't put on the gallery's walls", "your_home" in worlds.LEFT_OUT)
    words, folder = [], worlds.examples_folder()
    for file in sorted(os.listdir(folder)):
        if file.endswith(".py"):
            with open(os.path.join(folder, file), encoding="utf-8") as f:
                w = worlds.World(os.path.join(folder, file), False, f.read())
            words += [w.name] if w.kind == "words" else []
    check("only those that talk are on a page", words == ["guess_the_number", "hello", "primes", "web_request"], words)
    for k, arch, start in (("pools", hub.house.POOLS, "poolrooms"), ("home", hub.house.HOME, None)):
        p = arch.at + arch.matrix[:3, 2] * 1.5
        if k == "pools":
            h.fun.enter((p[0], arch.at[1], p[2]), v.view)
        else:
            h.fun.leave()
        h.at, h._was, h.pitch = (float(p[0]), float(p[2])), None, 0.0
        h.yaw = math.degrees(math.atan2(-arch.matrix[0, 2], -arch.matrix[2, 2]))
        count = []
        v.until(lambda: len(count) > 4, 30, "", count.append)
        check(f"{k}: not without a step", h.mode == "house", h.mode)
        v.shot(f"hub_{k}")
        v.until(lambda: h.mode == "going", 20, f"{k}: through it",
                lambda f: setattr(v.heads[-1], "stick", {0: (0.0, 1.0), 1: (0.0, 0.0)}))
        v.heads[-1].stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
        v.until(lambda: h.mode == "house", 90, f"{k}: and back")
        with open(os.path.join(v.folder, "began.json")) as f:
            began = json.load(f)
        check(f"{k}: what it's told", began == [start, os.path.join(h.shelf.folder, "homes")], began)
        high = h.fun.p[1] if h.fun.on else 0.0
        q = np.linalg.inv(arch.matrix) @ (h.at[0], high, h.at[1], 1.0)
        check(f"{k}: before its arch", h.fun.on == (k == "pools") and 0.8 < q[2] < 2.0 and abs(q[0]) < 0.3 and
              abs(q[1]) < 0.3, (h.at, q))
        check(f"{k}: by that", h._came is not None and h._came[1:] == (k, "arch"), h._came)
    v.close()


def test_a_second_window():
    """A headset for a window, while another's the one that was drawn into last: its things are in its own context."""
    first, view = gl.window("One", size=(64, 48)), gl.window("Two", size=(64, 48))
    first.begin()
    view._vr_tried, seen = True, []
    s = vr.start(view, vr.Pretend(size=(64, 64)), canvas=(64, 48), scale=1.0)

    def draw(f):
        seen.append(bool(scene.g.glIsVertexArray(s._quad.vao)))
        return len(seen) < 3
    gl.run(view, draw)
    check("what it draws with is there", seen == [True] * 3, seen)


def test_down_the_slide():
    _down_the_slide(False)


def test_down_the_slide_in_a_headset():
    _down_the_slide(True)


def test_the_way_back():
    """In a world of the hub's, Menu held has a button to warp back: a touch of it, and the world's over."""
    from andopy_gui import imgui, scene
    view = gl.window("world")
    view._vr_tried = True
    os.environ["ANDOPY_HUB"] = "1"
    head = vr.Pretend(size=(480, 480))
    s = vr.start(view, head, canvas=(960, 600), scale=1.2)
    ui, cam, mesh = imgui.Renderer(view), scene.Camera((0, 0, 3), (0, 0, 0)), scene.Mesh.cube(1.0)
    seen, saved, n, real, steady, liked = {}, [], [0], imgui.button, [0, None], dict(vr.settings())
    s.leaving = lambda: saved.append(1)

    def button(label, *size):
        out = real(label, *size)
        a, b = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        seen[label] = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        return out

    def draw(f):
        n[0] += 1
        head.buttons[0] = {"menu"} if not s.asking and not seen else set()
        spot = seen.get("Save, and warp back to the hub")
        if spot is not None and s.menu.shown:
            u, v = spot[0] / s.size[0] - 0.5, 0.5 - spot[1] / s.size[1]
            at = (s.menu.at @ (u * s.menu.wide, v * s.menu.high(s.size), 0, 1))[:3]
            hand = np.array((0.2, -0.3, -0.3))
            z = (hand - at) / np.linalg.norm(hand - at)
            x = np.cross((0.0, 1.0, 0.0), z)
            x /= np.linalg.norm(x)
            head.aim[1] = head.grip[1] = vr.Pose(hand, np.stack([x, np.cross(z, x), z], 1))
            # (a window's first frames aren't where it ends up: a press then would be of whatever has come to be there)
            steady[:] = (steady[0] + 1 if spot == steady[1] else 0), spot
            head.trigger[1] = 1.0 if steady[0] % 12 > 6 else 0.0
        scene.clear((0.2, 0.3, 0.4, 1))
        scene.draw(mesh, cam, f, color=(0.8, 0.5, 0.2))
        ui.new_frame(f)
        ui.render()
        return n[0] < 900
    imgui.button = button
    try:
        gl.run(view, draw)
    finally:
        imgui.button = real
        del os.environ["ANDOPY_HUB"]
    check("the way back's there, and no way to quit besides", "Quit" not in seen and
          "Save, and warp back to the hub" in seen, list(seen))
    check("and it's over, saved", s.quitting and saved == [1] and n[0] < 900, (s.quitting, saved, n))
    check("nothing else was touched", vr.settings() == liked, (vr.settings(), liked))
    vr.stop(view)
    view.master.destroy()


def test_a_portal_back():
    """A world to walk about in has a portal of its own, by where you begin: through it you're in the hub again, in a
    headset and on a screen."""
    for headset in (True, False):
        v = Visit({"walk": WALK}, headset)
        h, said = v.hub, []
        v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
        h.go(h.shelf.worlds[0], h.house.arches[0])
        v.until(lambda: h.mode != "house", 10, "it's gone to")

        def heard(f):
            if h.run is not None:
                said[:] = [h.run.said]
        v.until(lambda: h.mode == "house", 60, "back by its portal", heard)
        text = said[0] if said else ""
        check("it's by the portal that it ended", "through it" in text and "never" not in text, text)
        check("it was given a picture of the hub", f"a picture: True a headset: {headset}" in text, text)
        check("nothing went wrong", h.report is None, h.report)
        v.close()


def test_where_the_portal_goes():
    """The portal back (andopy_gui.wayback): only in the hub's worlds; behind you, or where there's room; and what
    counts as going through it."""
    from andopy_gui import wayback
    view, left, real = object(), [], wayback.leave
    here, looking = np.zeros(3), (0.0, 0.0, 1.0)
    w = wayback.Way(view)
    w.at(here, looking)
    check("none without the hub", not w.on and w.matrix is None and not w.step((0, 0, -5)))
    os.environ["ANDOPY_HUB"] = "1"
    wayback.leave = lambda *a: left.append(a)
    try:
        def walked(*spots, ahead=None, drawn=True, **kw):
            """Whether these steps take you through it."""
            q = wayback.Way(view, "save")
            q.at(here, looking, **kw)
            q.drawn = drawn
            return any([q.step(s, ahead) for s in spots])
        w = wayback.Way(view)
        w.at(here, looking)
        m = w.matrix
        check("it's behind you, and faces you", m[2, 3] < -1.4 and abs(m[0, 3]) < 1e-6 and m[2, 2] > 0.99, m)
        z = m[2, 3]
        check("through it", walked((0, 0, z + 0.3), (0, 0, z - 0.1), ahead=(0, 0, -1)) and left[-1] == (view, "save"))
        check("from behind it too", walked((0, 0, z - 0.3), (0, 0, z + 0.1), ahead=(0, 0, 1)))
        check("not if it's never been seen", not walked((0, 0, z + 0.3), (0, 0, z - 0.1), drawn=False))
        check("not backwards", not walked((0, 0, z + 0.3), (0, 0, z - 0.1), ahead=(0, 0, 1)))
        check("not beside it", not walked((1.2, 0, z + 0.3), (1.2, 0, z - 0.1)))
        check("not when you're carried off", not walked((0, 0, z + 3), (0, 0, z - 3)))
        w.at(here, looking, lambda p: 0.0 if p[2] > -1.0 else None)
        x, z = w.matrix[0, 3], w.matrix[2, 3]
        check("somewhere else, with a wall behind you", w.matrix is not None and math.hypot(x, z) < 4 and z > -1.0,
              w.matrix)
        w.at(here, looking, lambda p: 0.0 if abs(p[0]) < 0.4 and abs(p[2]) < 0.9 else None)
        m = w.matrix
        inside = [m[:3, 3] + m[:3, 2] * k for k in (0.8, 0.5, 0.3)]
        w.drawn = True
        w.step(inside[0])
        check("on a wall, in a cupboard, and still to be gone through", abs(m[2, 3]) < 1.0 and
              any([w.step(p) for p in inside[1:]]), m)
        w.at(here, looking, lambda p: None)
        check("never on top of you", np.linalg.norm(w.matrix[:3, 3]) > 1.4, w.matrix)
        w.at(here, looking, lambda p: None if np.linalg.norm(p) < 0.7 else 0.0)
        check("nor put off by what's at your feet", w.matrix[2, 3] < -1.4 and w._before == 0.0, w.matrix)
        w.at(here, looking, aside=True)
        check("aside, for a camera behind you", abs(w.matrix[0, 3]) > 2.0, w.matrix)
        w.reset()
        check("and nowhere again", w.matrix is None and not w.gone)
        solid = wayback.clear(lambda p, r: p + (0.2, 0, 0) if p[0] < 0 else p, lambda p: 3.0)
        check("a game's own walls are walls", solid((-1.0, 0, 0)) is None and solid((1.0, 0, 0)) == 3.0)
    finally:
        wayback.leave = real
        del os.environ["ANDOPY_HUB"]


def test_worlds_that_only_talk_or_go_wrong():
    v = Visit({"bad": BAD, "talk": TALK})
    h = v.hub
    v.until(lambda: h.mode == "house", what="the house is up")
    h.go(h.shelf.worlds[0], h.house.arches[0])
    v.until(lambda: h.mode == "house", 40, "back at once")
    check("what went wrong is said", h.report and "ZeroDivisionError" in h.report[1], h.report)
    v.until(lambda: h.shut == 0, 10, "the eyes open")
    v.shot("hub_wrong")
    h._told()
    h.go(h.shelf.worlds[1], h.house.arches[1])
    v.until(lambda: h.mode == "house" and h.report, 40, "it's told")
    said = h.report[1] if h.report != "says" else h.run.said
    check("what it said is there", "hello from a world" in said, h.report)
    v.shot("hub_talk")
    h._told()
    check("and done with", h.report is None and h.run is None)
    with open(os.path.join(v.folder, "later.py"), "w") as f:
        f.write(CUBE % 10)
    v.until(lambda: len(h.shelf.worlds) == 3, 10, "one more portal")
    v.close()


ASK = '''"""Ask: it wants to know who you are."""
import sys
who = input("Who are you? ")
print("\\033[1;33mHello,", who, sys.stdin.isatty(), "\\033[0m")
while input("> ") != "Bye!":
    pass
'''


def _finger(v):
    """What points the right hand at a pixel of the page that floats before you."""
    def aim(x, y):
        s = vr.stage(v.view)
        p, (w, h) = s.menu, s.size
        to = (p.at @ ((x / w - 0.5) * p.wide, (0.5 - y / h) * p.high(s.size), 0.0, 1.0))[:3]
        at = np.array((0.2, -0.3, -0.2))
        d = to - at
        R = vr.turned(math.degrees(math.atan2(-d[0], -d[2])), math.degrees(math.asin(d[1] / np.linalg.norm(d))))
        v.heads[-1].aim[1] = v.heads[-1].grip[1] = vr.Pose(at, R)
    return aim


def _press(v, at):
    """For each frame: points there and pulls the trigger."""
    aim = _finger(v)
    for held in (0.0, 0.0, 1.0, 1.0, 0.0):
        aim(*at)
        v.heads[-1].trigger[1] = held
        yield


def test_programs_on_a_page():
    """A console program, answered on the floating keyboard; and one with a window, seen and clicked."""
    with open(os.path.join(HERE, "..", "pc", "other.py"), encoding="utf-8") as f:
        window = '"""Window: four colours."""\nimport sys\nsys.argv = ["x", "Four colours"]\n' + f.read()
    v = Visit({"ask": ASK, "window": window})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    kinds = {w.name: w.kind for w in h.shelf.worlds}
    check("what kind each is", kinds == {"ask": "words", "window": "windows"}, kinds)
    h.go(next(w for w in h.shelf.worlds if w.name == "ask"), h.house.arches[0])
    v.until(lambda: h.report == "says" and "Who are you?" in h.run.said, 40, "it asks")
    v.until(lambda: h.pane.board.spots and h.shut == 0, 10, "there's a keyboard")

    def write(text):
        for c in re.findall(r"<\w+>|.", text):
            name = c.strip("<>") if len(c) > 1 else next(
                (k for k in h.pane.board.spots if len(k) < 3 and c in (k[0], k[-1]) and k not in ("Up", )), c.lower())
            if len(c) == 1 and (c.isupper() or len(name) == 2 and c == name[1]):
                yield from _press(v, h.pane.board.spots["Shift"])
            yield from _press(v, h.pane.board.spots[name])
    run = write("Bon<Back>b!<Enter>")
    v.until(lambda: next(run, True), 60, "it's typed")
    v.until(lambda: "Hello, Bob! True" in h.run.said, 10, "and answered: it's a real terminal")
    v.shot("hub_page_console")
    run = write("Bye!<Enter>")
    v.until(lambda: next(run, True), 60, "it's told to go")
    v.until(lambda: h.run.term.over == 0, 10, "it has gone")
    h._told()
    check("and that's that", h.report is None and h.run is None and h.pane is None, h.report)

    h.go(next(w for w in h.shelf.worlds if w.name == "window"), h.house.arches[1])
    v.until(lambda: h.report == "says" and h.pane.shown and h.shut == 0, 40, "its window's on the page")
    p = h.pane
    check("just that one", [s.window.title for s in p.seen] == ["Four colours"] and p.tab == p.seen[0].window.id,
          p.seen)
    x0, y0, x1, y1 = p.shown[0][1]
    run = _press(v, (x0 + (x1 - x0) * 0.75, y0 + (y1 - y0) * 0.75))
    v.until(lambda: next(run, True), 20, "it's clicked")
    v.shot("hub_page_window")
    run = write("z")
    v.until(lambda: next(run, True), 20, "and typed at")
    v.until(lambda: re.search(r"press 0 4[78]\d 2[67]\d", h.run.said) and "down 90" in h.run.said, 10,
            "it was clicked there, and got the key")
    h._told()
    check("and it's gone", h.report is None and h.run is None and p.seen == [], h.report)
    v.close()


def test_a_program_alone():
    """andopy run --vr of a console program: on a page of its own; and which programs need none."""
    folder = tempfile.mkdtemp(prefix="andopy-alone-")
    texts = {"ask": ASK, "game": "import helper\n", "helper": "from andopy_gui import gl\n",
             "odd": "import odd, tkinter\n",
             "cube": CUBE % 60}
    paths = {k: os.path.join(folder, k + ".py") for k in texts}
    for k, text in texts.items():
        with open(paths[k], "w", encoding="utf-8") as f:
            f.write(text)
    got = {k: alone.immersive(p) for k, p in paths.items()}
    check("which draw a world", got == {"ask": False, "game": True, "helper": True, "odd": False, "cube": True}, got)
    os.environ["ANDOPY_VR"] = "pretend"
    view = gl.window("alone", size=(1100, 720))
    page = alone.Alone(view, paths["ask"])
    end = time.perf_counter() + 40

    def until(when, what):
        gl.run(view, lambda f: page.frame(f) and not when() and time.perf_counter() < end)
        check(what, when(), page.run.said)
    until(lambda: "Who are you?" in page.run.said and page.pane.board.spots, "it asks, on a page with a keyboard")
    check("in the headset", vr.stage(view) is not None)
    if SHOTS:
        view._vr.step(page.frame, os.path.join(SHOTS, "alone.png"))
    page.run.term.type("Bob\nBye!\n")
    until(lambda: page.run.term.over is not None, "it has been answered, and has gone")
    check("what it said", "Hello, Bob True" in page.run.said, page.run.said)
    page.close()
    check("what it ended with", page.code == 0, page.code)
    vr.stop(view)
    shutil.rmtree(folder, ignore_errors=True)


class Hands:
    """Puts the pretend headset's hands on things in the house."""

    def __init__(self, v):
        self.v, self.hub = v, v.hub

    def put(self, i, p, tip=True, tilt=-30):
        """A hand's forefinger's end (or its fist) at a place in the house."""
        s, h = vr.stage(self.v.view), self.v.heads[-1]
        W = np.array(s.world.origin, float)
        W[:3, 3] += (self.hub.at[0], self.hub.high, self.hub.at[1])
        q = (np.linalg.inv(W) @ (*p, 1.0))[:3]
        R = vr.turned(tilt=tilt)
        h.aim[i] = h.grip[i] = vr.Pose(q - R @ (0.0, 0.012, -0.105) if tip else q, R)
        h.aim[i] = vr.Pose(h.grip[i].p, R)

    def type(self, text):
        """For each frame: presses keys, one after another: letters, or names in <>."""
        board = self.hub.desk.board
        for name in re.findall(r"<(\w+)>|(.)", text):
            k = next(k for k in board.keys if (name[0] == k.name if name[0] else name[1] in (k.signs or ())))
            shift = name[1] and name[1] != k.signs[0]
            for q in [next(k for k in board.keys if k.name == "Shift")] * bool(shift) + [k]:
                for up in (0.03, -0.008, 0.03):              # (held no longer: a slow machine would have it repeat)
                    self.put(1, (desk.BOARD[0] + q.v, desk.BOARD[1] + up, q.u))
                    yield


def lit_keys(h):
    """The mean colour of what's bright on the keyboard, drawn by itself from over it."""
    from andopy_gui.gl import gles as g
    from andopy_gui.hub import place as shown
    n, d = 512, h.desk
    f, t = g.glGenFramebuffers(1), scene.Texture(width=n, height=n, repeat=False)
    was, port = (g.ctypes.c_int * 1)(), (g.ctypes.c_int * 4)()
    g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING, was)
    g.glGetIntegerv(g.GL_VIEWPORT, port)
    g.glBindFramebuffer(g.GL_FRAMEBUFFER, f)
    g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, t.id, 0)
    g.glViewport(0, 0, n, n)
    g.glDisable(g.GL_DEPTH_TEST)
    cut = g.glIsEnabled(g.GL_SCISSOR_TEST)
    g.glDisable(g.GL_SCISSOR_TEST)
    g.glClearColor(0, 0, 0, 1)
    g.glClear(g.GL_COLOR_BUFFER_BIT)
    glow = h.place.glow
    kept = glow.view, glow.proj
    glow.view = scene.look_at((0, 0.5, 0), (0, 0, 0), (1, 0, 0))
    glow.proj = scene.perspective(60, 1.0, 0.05, 5.0)
    back = shown.place((-desk.BOARD[0], -desk.BOARD[1], 0.0))
    m = back @ shown.place((desk.BOARD[0], desk.BOARD[1], 0.0))
    glow.draw("keys", d.caps, m, d.letters, **d.app.lights.how(back))
    glow.view, glow.proj = kept
    out = (g.ctypes.c_ubyte * (n * n * 4))()
    g.glReadPixels(0, 0, n, n, g.GL_RGBA, g.GL_UNSIGNED_BYTE, out)
    g.glBindFramebuffer(g.GL_FRAMEBUFFER, was[0])
    g.glViewport(*port)
    if cut:
        g.glEnable(g.GL_SCISSOR_TEST)
    g.glDeleteFramebuffers([f])
    t.delete()
    a = np.frombuffer(out, np.uint8).reshape(-1, 4)[:, :3].astype(float)
    return a[a.max(1) > 130].mean(0)


def test_the_computer():
    v = Visit({"cube": CUBE % 60, "talk": TALK})
    h, hands = v.hub, Hands(v)
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    app = h.desk.app
    h.at, h.yaw = (9.2, 0.0), 90.0
    seen = []
    v.until(lambda: h.desk.near(h.at) and len(seen) > 3, 20, "at the desk", seen.append)
    v.shot("hub_desk_standing")
    v.heads[-1].head = vr.Pose((0.3, 0.2, 0.25))           # (they're not in the middle of their own room)
    h.sit()
    v.until(lambda: h.shut == 0, 5, "sat down")
    check("their own head's at the desk", np.allclose(h.head(), (desk.SEAT[0], desk.SAT, 0.0), atol=0.02), h.head())
    check("the keys are in reach", desk.BOARD[0] - h.head()[0] < 0.36, h.head())
    v.shot("hub_desk_sat")
    v.heads[-1].head = vr.Pose()
    h.sit()
    v.until(lambda: h.shut == 0, 5, "sat down again")
    app.open(os.path.join(v.folder, "talk.py"))
    pushed, frames = [], []

    def spot(what):
        """Where a word on the screen is, by the app's own layout: the editor's middle."""
        return {"code": (0.45, 0.2)}[what]

    def play():
        s, head = vr.stage(v.view), v.heads[-1]
        yield
        yield
        check("the screen's on", s.more == [h.desk.screen] and s._strip == h.desk.wide > 900, (s.more, s._strip))
        # the mouse: taken hold of, pushed to the program, and clicked
        m = lambda: (h.desk.mouse[0], desk.TOP + 0.03, h.desk.mouse[1])  # noqa: E731
        hands.put(1, m(), False)
        yield
        yield
        head.squeeze[1] = 1.0
        yield
        yield
        check("it's held", h.desk.held is not None)
        was, at = m(), list(h.desk.at)
        u, w = spot("code")
        by = (u * h.desk.wide - at[0]) / desk.SPEED, (w * h.desk.high - at[1]) / desk.SPEED
        for k in range(8):
            hands.put(1, (was[0] - by[1] * (k + 1) / 8, was[1], was[2] + by[0] * (k + 1) / 8), False)
            yield
        yield
        check("it points there", abs(h.desk.at[0] - u * h.desk.wide) < 15, (h.desk.at, by))
        head.trigger[1] = 1.0
        yield
        yield
        head.trigger[1] = 0.0
        for _ in range(4):
            yield
        pushed.append(1)
        yield
        check("the program's being written in", h.ui.io.want_text_input)
        # pushed on and on, off the pad and a little up, it's stopped by the edges of the screen, and only by those
        was, ends = m(), []
        for x, z in ((0.0, 0.6), (0.0, -0.6), (0.3, 0.0), (-0.3, 0.0)):
            for k in range(1, 7):
                hands.put(1, (was[0] + x * k / 6, was[1] + 0.12, was[2] + z * k / 6), False)
                yield
            yield
            ends.append((*h.desk.at, *h.desk.mouse))
        W, H = h.desk.wide - 1, h.desk.high - 1
        check("the arrow gets to every edge without letting go", h.desk.held is not None and ends[0][0] == W and
              ends[1][0] == 0 and ends[2][1] == 0 and ends[3][1] == H, ends)
        check("and the mouse stays on the desk, clear of the keys", all(
            abs(e[2] - house.DESK[0]) < 0.36 and 8 * desk.PITCH + desk.MOUSE[0] < e[3] < 0.8 for e in ends), ends)
        head.squeeze[1] = 0.0
        yield
        yield
        before = app.text
        yield from hands.type("<Home>x = 1 + 2<Enter># Hi!<Back>?")
        for _ in range(6):
            yield
        check("it's typed", "x = 1 + 2\n# Hi?" in app.text, app.text)
        frames.append(before)
        app.undo()
        yield
        check("and undone", "Hi" not in app.text or app.text != before, app.text)
        app.undo(False)
        yield
        app._put.append("(")                             # a sign from the row
        app._focus = True
        for _ in range(6):
            yield
        check("a sign goes in", app.text.count("(") == before.count("(") + 1, app.text)
        yield from hands.type("<Save>")
        for _ in range(4):
            yield
        check("saved", worlds._read(app.path) == app.text and not app.dirty)
        # its lights: a colour's on the keys, in the tower and round the mouse, and it's kept
        app.page, L = "lights", app.lights
        yield
        seen_lit = {}
        for now in ("red", "green", "off", "aurora"):
            L.set(now)
            yield
            yield
            seen_lit[now] = lit_keys(h)
        r, gr, off = (seen_lit[k] for k in ("red", "green", "off"))
        check("the keys are lit as they're told to be", r[0] > 2 * r[1] and gr[1] > 2 * gr[0] and
              max(off) < 1.6 * min(off) and seen_lit["aurora"].max() > 1.25 * seen_lit["aurora"].min(), seen_lit)
        check("and it's kept", lights.Lights().now == "aurora")
        for bad in ("puce", None):
            try:
                L.set(bad)
                check(f"no such lights as {bad}", False)
            except ValueError:
                pass
        app.page = "code"
        yield
        frames.append(1)

    steps, over = play(), []

    def step(f):
        if not over and next(steps, over) is over:
            over.append(1)
    v.until(lambda: bool(over), 60, "it's all been done", step)
    v.shot("hub_desk")
    app.helps = True
    app.it.lines = [assistant.Line("you", "Make it talk more"), assistant.Line("it", "It says two things now.")]
    app.make("Glass pond")
    v.until(lambda: h.place.here is not None and h.place.here.title == "Glass pond", 10, "a new one, and its portal")
    v.heads[-1].grip[1] = vr.Pose((0.2, -0.4, -0.3))
    v.shot("hub_desk_help")
    app.open(os.path.join(v.folder, "talk.py"))
    app._show('import time\ntime.sleep(0.5)\nprint("spoken from the desk")\n')
    app.run()
    v.until(lambda: h.mode == "going", 5, "it runs")
    v.until(lambda: h.mode == "house" and h.run is None and "spoken" in app.said, 10, "and at the desk again")
    check("still sitting", h.seated and h.report is None)
    h.stand()
    check("stood up", not h.seated and h.high == hub.EYE)
    v.close()


def test_a_cabinet_ends_on_windows():
    """There a file's rewound as it's mapped, and closing one that had been read ahead went wrong (Errno 22)."""
    import mmap
    from andopy_gui import cabinet
    real, path = mmap.mmap, os.path.join(tempfile.mkdtemp(prefix="andopy-link-"), "link")

    def rewinds(fd, *more, **named):
        os.lseek(fd, 0, os.SEEK_SET)
        return real(fd, *more, **named)
    mmap.mmap = rewinds
    try:
        hub, game = cabinet.Link(path, make=True), cabinet.Link(path)
        hub.put(volume=0.5, over=True)
        check("both ends have the file", game.read()[1:] == (0.5, True, True), game.read())
        hub.close()
        game.close()
        check("they're both closed, once and again", hub.close() is None and hub.map is None)
    finally:
        mmap.mmap = real
    os.remove(path)


def test_the_arcade():
    """A cabinet's stick and buttons, by hand; and its other games."""
    at_the_arcade(0)


def test_the_arcade_goes_on():
    """The player's own controllers; a game that waits for them; and one that breaks."""
    at_the_arcade(1)


def at_the_arcade(part):
    if os.path.exists(arcade._path()):                   # (what the other part has put on one)
        os.remove(arcade._path())
    v = Visit({"echo": ECHO, "cube": CUBE % 60})
    h, head, A = v.hub, v.heads[-1], v.hub.arcade
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    check("Andopy's games, then the player's", [w.name for w in A.games()][:3] == list(arcade.FIRST[:3]) and
          [w.name for w in A.games()][-2:] == ["cube", "echo"], A.games())
    c = A.all[1]
    check("each has its own", [q.world.name for q in A.all] == [*arcade.FIRST, *arcade.UPSTAIRS],
          [q.world for q in A.all])
    A.put(c, next(w for w in A.games() if w.name == "echo"))
    check("it's remembered", arcade.Arcade(h.shelf, h.sound).names[1] == "echo")
    h.at, h.yaw, h.pitch = (8.6, -4.9), 270.0, -8.0
    v.until(lambda: h.gaming, 5, "in the game room")
    if not part:
        v.shot("hub_arcade")
    p = (c.at @ (0, 0, 0.78, 1))[:3]
    h.at, h.yaw = (float(p[0]), float(p[2])), 270.0
    v.until(lambda: A.near is c, 5, "before a cabinet")
    if not part:
        v.shot("hub_cabinet")

    def reach(i, x, y, z, tip=True):
        """Puts a hand (its fingertip, or its grip) somewhere on the panel: right, up from it, towards the player."""
        s = vr.stage(v.view)
        W = np.array(s.world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        q = (np.linalg.inv(W) @ c.at @ upright.PANEL @ (x, y, z, 1.0))[:3]
        R = vr.turned(0.0, -35.0)
        off = s.hands[i].tip - s.hands[i].grip.p if tip and s.hands[i].here else np.zeros(3)
        head.grip[i], head.aim[i] = vr.Pose(q - off, R), vr.Pose(q - off, R)

    def said():
        return c.run.said if c.on else ""

    def wait(n=5):
        for _ in range(n):
            yield

    def till(when, most=5.0):
        end = v.time + most
        while not when() and v.time < end:
            yield

    def press(name):
        _, _, x, z, r = upright.BUTTONS[name]
        for y in (0.06, 0.06, 0.05, 0.02, 0.006, 0.004, 0.004, 0.004, 0.004):
            reach(1, x, y, z)
            yield
        check(f"{name} is down", name in c.held, c.held)
        yield
        for y in (0.02, 0.05, 0.06):
            reach(1, x, y, z)
            yield
        check("and up", not c.held, c.held)

    def colour():
        at = arcade.cabinet.PIXELS + c.link.frames % 3 * c.link.each
        return tuple(int(n) for n in c.link.map[at:at + 3])

    def begin():
        yield from wait()
        check("nothing's running", not any(q.on for q in A.all))
        yield from press("a")
        check("a button begins it", c.on)
        yield from till(lambda: c.fresh, 30)
        check("it's on its screen", c.fresh and c.texture is not None, (c.wrong, said()))

    def by_hand():
        yield from begin()
        yield from wait()
        yield from press("rb")
        yield from till(lambda: "pressed rb" in said())
        check("its program was told", "pressed rb" in said(), said()[-60:])
        # the stick
        x, z = upright.STICK
        reach(0, x, upright.TALL, z, False)
        yield from wait(3)
        check("near isn't holding", A.holding[0] is None)
        head.squeeze[0] = 1.0
        yield from wait(3)
        check("the grip takes the stick", A.holding[0] is c)
        reach(0, x + arcade.PULL * 1.5, upright.TALL, z, False)
        yield from till(lambda: colour()[0] > 240)
        check("it goes as far as it goes", abs(c.lean[0] - 1.0) < 0.05 and abs(c.lean[1]) < 0.1, c.lean)
        check("and its game sees it", colour()[0] > 240 and 110 < colour()[1] < 145, colour())
        check("nobody has walked", abs(h.at[0] - p[0]) < 0.01)
        v.shot("hub_cabinet_stick")
        yield
        reach(1, upright.BUTTONS["y"][2], 0.05, upright.BUTTONS["y"][3])
        yield from wait(2)
        yield from press("y")
        head.squeeze[0] = 0.0
        yield from till(lambda: abs(c.lean).max() < 0.02 and colour()[0] < 145)
        check("let go of, it stands up", abs(c.lean).max() < 0.02 and 110 < colour()[0] < 145, (c.lean, colour()))
        # the other games
        reach(0, 0, 0.6, 0.5, False)
        yield from press("games")
        check("the list", c.choosing and A.games()[c.pick] is c.world)
        v.shot("hub_cabinet_list")
        yield
        yield from press("b")
        check("and back, with its game none the wiser", not c.choosing and c.on and "pressed b" not in said())

    def goes_on():
        s = vr.stage(v.view)
        yield from begin()
        reach(1, 0.1, 0.5, 0.6)
        yield from wait()
        head.buttons[1] = {"first"}
        yield from wait()
        check("A: the controllers are the cabinet's", A.playing is c and s.lend, A.playing)
        head.buttons[1] = set()
        yield from wait()
        head.stick[0], head.buttons[0] = (0.0, 1.0), {"first"}
        yield from till(lambda: "pressed x" in said() and colour()[1] < 15)
        check("X and up", "pressed x" in said() and colour()[1] < 15, (said()[-60:], colour()))
        check("still nobody walks", abs(h.at[0] - p[0]) < 0.01)
        head.stick[0], head.buttons[0] = (0.0, 0.0), {"menu", "first"}
        yield from wait()
        head.buttons[0] = set()
        yield from wait(12)
        check("Menu + X: they're back", A.playing is None and not s.lend and not h.menu_open)
        # it waits while nobody's there
        h.at, h._was = (10.8, -8.8), None
        yield from wait(12)
        n = c.link.frames
        yield from wait(12)
        check("it waits", c.on and c.link.frames == n, (n, c.link.frames))
        h.at, h._was = (float(p[0]), float(p[2])), None
        yield from till(lambda: c.link.frames > n + 5)
        check("and goes on", c.link.frames > n + 5, (n, c.link.frames))
        # it breaks
        yield from press("b")
        yield from till(lambda: not c.on, 10)
        check("out of order", not c.on and "ZeroDivisionError" in c.wrong, c.wrong)
        yield
        v.shot("hub_cabinet_broken")
        yield
        yield from press("a")
        check("a button tries again", c.on)
        A.begin(A.all[0])
        A.begin(A.all[2])
        check("no more than two", sum(q.on for q in A.all) == arcade.MOST and not c.on)
    run = goes_on() if part else by_hand()
    done = []

    def step(f):
        if not done and next(run, "over") == "over":
            done.append(1)
    v.until(lambda: bool(done), 90, "played through", step)
    runs = [q.run for q in A.all if q.on]
    v.close()
    check("they all end with the hub", runs and all(r.over for r in runs) and not A.ending)


def test_the_arcade_on_a_screen():
    """With keys: E before a cabinet, and it's before your eyes; Escape, and you've stood back."""
    v = Visit({"echo": ECHO}, vr_=False)
    h, A = v.hub, v.hub.arcade
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    c = A.all[3]
    A.put(c, next(w for w in A.games() if w.name == "echo"))
    p = (c.at @ (0, 0, 0.9, 1))[:3]
    h.at, h.yaw, h.pitch = (float(p[0]), float(p[2])), 0.0, -10.0
    v.until(lambda: A.near is c, 5, "before it")
    v.flat("hub_cabinet_flat")
    h._step_up(c)
    v.until(lambda: c.fresh, 30, "it's on")
    n = [0]

    def keys(f):
        n[0] += 1
        if n[0] == 4:
            h.keys.held.update({"right", "z"})
    v.until(lambda: "pressed a" in c.run.said and n[0] > 8, 20, "the keys are its buttons", keys)
    check("and its stick", c.state.axes["lx"] == 1.0 and h._played is c, c.state.axes)
    v.flat("hub_cabinet_played")
    h.keys.held.clear()
    h._step_back()
    v.until(lambda: h.shut == 0, 5, "stood back")
    check("on your feet", A.playing is None and h.high == hub.EYE and A.near is c and c.on, (h.high, A.near))
    v.close()


def test_the_arcade_upstairs():
    """The row of cabinets in the fun hall, on its first floor: one's played there, and nothing's begun below it."""
    from andopy_gui.hub import playhall
    v = Visit({"echo": ECHO}, vr_=False)
    h, A = v.hub, v.hub.arcade
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    row = A.all[-len(playhall.CABINETS):]
    c = min(row, key=lambda q: abs(q.at[2, 3] + 11.6))    # (over the claw machine)
    p = (c.at @ (0, 0, 0.9, 1))[:3]
    h.at, h.yaw, h.pitch = (float(p[0]), float(p[2])), 270.0, -10.0
    h.fun.enter((p[0], playhall.UP, p[2]), v.view)
    v.until(lambda: A.near is c, 5, "before it")
    check("only the cabinet", h.fun.games.near is None and abs(h.fun.p[1] - playhall.UP) < 0.05,
          (h.fun.games.near, h.fun.p))
    v.until(lambda: all(q.card is not None for q in A.seen()), 9, "they've all something on")
    check("they've pictures before they're played", all(
        os.path.exists(os.path.join(arcade.CARDS, n + ".png")) for n in arcade.OURS))
    v.flat("hub_arcade_upstairs")
    A.put(c, next(w for w in A.games() if w.name == "echo"))
    h._step_up(c)
    v.until(lambda: c.fresh, 30, "it's on")
    check("before your eyes", h._played is c and h.high > playhall.UP + 1.0, h.high)
    h._step_back()
    v.until(lambda: h.shut == 0, 5, "stood back")
    check("still upstairs", A.near is c and abs(h.high - playhall.UP - hub.EYE) < 0.1, h.high)
    h.fun.enter((p[0], 0.0, p[2]), v.view)
    v.until(lambda: h.high < 2.0, 5, "down below")
    check("and not from the floor below", A.near is None, A.near)
    v.close()


def test_the_arcade_upstairs_by_hand():
    """Up there hands are solid, and so are the cabinets: but not where their buttons are."""
    from andopy_gui.hub import playhall
    v = Visit({"echo": ECHO})
    h, A, head = v.hub, v.hub.arcade, v.heads[-1]
    A.begin = lambda c: None                             # (or a press starts its game: one more program, drawing)
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    c = A.all[-1]
    p = (c.at @ (0, 0, 0.9, 1))[:3]
    h.yaw, h.pitch = math.degrees(math.atan2(c.at[0, 2], c.at[2, 2])), 0.0
    h.at = float(p[0]), float(p[2])
    h.fun.enter((p[0], playhall.UP, p[2]), v.view)
    v.until(lambda: A.near is c, 5, "before it")

    def at(f):
        W = np.array(v.view._vr.world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        name = list(upright.BUTTONS)[int(v.time * 3) % len(upright.BUTTONS)]
        _, _, x, z, r = upright.BUTTONS[name]
        s, y = v.view._vr, 0.06 if v.time * 3 % 1 < 0.5 else 0.004
        R = vr.turned(0.0, -35.0)
        off = s.hands[1].tip - s.hands[1].grip.p
        head.grip[1] = head.aim[1] = vr.Pose((np.linalg.inv(W) @ c.at @ upright.PANEL @ (x, y, z, 1.0))[:3] - off, R)
        hand = h.fun.world.hands
        hand = hand[1].body if hand is not None else None
        if hand is not None:
            held.update(c.held)
            apart.append(math.dist(hand.matrix[:3, 3], (W @ (*s.hands[1].grip.p, 1.0))[:3]))
    held, apart, end = set(), [], v.time + 3             # (once round them all, and a bit)
    v.until(lambda: v.time > end, 20, "every button's been tried", at)
    check("its buttons go down", len(held) >= 5, held)
    check("and nothing keeps the hand from them", len(apart) > 9 and np.median(apart) < 0.06, np.median(apart))
    head.grip[1] = head.aim[1] = vr.Pose((0.2, -0.5, -0.2))
    v.until(lambda: v.time > end + 1.5, 20, "and walked at it",
            lambda f: setattr(head, "stick", {0: (0.0, 1.0), 1: (0.0, 0.0)}))
    q = np.linalg.inv(c.at) @ (*h.fun.p, 1.0)
    check("one doesn't walk into it", q[2] > 0.55, q)
    v.close()


def test_round_the_furniture():
    """Who walks straight at a chair goes round it, however it's turned; and up to a cabinet as near as it's played."""
    h = house.House(8)

    def pushes(p, q):
        for i in range(8 * 60):
            d = math.dist(p, q)
            if d < 0.15:
                return True
            p = h.walk(p, ((q[0] - p[0]) / d * 0.035, (q[1] - p[1]) / d * 0.035))
        return False
    for a, b in (((10.2, -5.6), (10.9, -8.2)), ((9.4, -4.8), (11.9, -8.4)), ((8.8, -4.6), (7.0, -8.6)),
                 ((0.0, 0.0), (-9.7, 0.0)), ((9.0, -1.5), (0.0, 0.0))):
        check("one gets by", pushes(a, b), (a, b))
        check("and back", pushes(b, a), (b, a))
    check("out of the couch, for who's put in it", not h.inside(*house.COUCH) and pushes(house.COUCH, (8.85, -5.0)))
    c = np.linalg.inv(house.place(*house.ARCADES[1][:2]))
    p = h.walk((8.0, -4.82), (-2.0, 0.0))
    check("near enough to a cabinet, and not in it", 0.6 < (c @ (p[0], 0.0, p[1], 1.0))[2] < 0.75, p)


def test_no_holes():
    """No way to see out of the house, between its walls, floors and ceilings. (A seam's a pixel or two.)"""
    view, seen = gl.window("holes"), []
    gl.run(view, lambda f: seen.append(holes.look(house.House(12))) or False)
    worst = sorted(seen[0], key=lambda q: -q[2])
    check("no holes in the house", not worst or worst[0][2] <= 4 and len(worst) < 60, (len(worst), worst[:12]))
    view.master.destroy()


def test_the_tv():
    """Another program's window on the TV: seen, played in each way, and the controllers back again."""
    v = Visit({"cube": CUBE % 60})
    h, head, T = v.hub, v.heads[-1], v.hub.tv
    path = os.path.join(v.folder, "said.txt")
    with open(path, "w") as f:
        other = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "pc", "other.py"), "Four colours"],
                                 stdout=f)

    def said():
        with open(path) as f:
            return f.read().split("\n")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    for a, by in (((8.85, -2.0), -0.05), ((8.85, -4.6), 0.05)):
        got = a
        for _ in range(100):
            got = h.house.walk(got, (0.0, by))
        check("the study and the game room are side by side", got[1] < -5.0 if by < 0 else got[1] > -0.5, (a, got))
    h.at, h.yaw = (8.85, -2.0), 180.0                   # by the computer: its page is up, then in on foot
    v.until(lambda: h.desk.screen in vr.stage(v.view).more and vr.stage(v.view)._strip > 0, 10, "in the study")
    check("the TV hasn't been seen yet", T.screen.area is None)
    head.stick[0] = 0.0, 1.0
    v.until(lambda: h.gaming, 20, "walked into the game room")
    v.until(lambda: h.at[1] < -4.2, 10, "and up to the TV")
    head.stick[0] = 0.0, -1.0
    v.until(lambda: h.at_desk, 20, "and back to the computer")
    head.stick[0] = 0.0, 0.0
    h.at, h.yaw = (8.85, -4.4), 180.0
    v.until(lambda: h.gaming and T.list, 10, "in the game room, with a list")
    v.shot("hub_tv_standing")
    check("the computer's not here", not h.at_desk and vr.stage(v.view).more == [T.screen])
    h.lounge()
    v.until(lambda: h.shut == 0, 5, "sat down")

    def aim(i, u, w):
        """Points a hand at a place on the TV, 0 to 1 from the left and the top."""
        p = np.array(tv.AT) + ((u - 0.5) * tv.WIDE, (0.5 - w) * tv.HIGH, 0)
        s = vr.stage(v.view)
        W = np.array(s.world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        to, at = (np.linalg.inv(W) @ (*p, 1.0))[:3], np.array((0.2, -0.3, -0.2))
        d = to - at
        R = vr.turned(math.degrees(math.atan2(-d[0], -d[2])), math.degrees(math.asin(d[1] / np.linalg.norm(d))))
        head.aim[i], head.grip[i] = vr.Pose(at, R), vr.Pose(at, R)

    def wait(n=4):
        for _ in range(n):
            yield

    def play():
        s = vr.stage(v.view)
        yield from wait()
        n = next(i for i, w in enumerate(T.list) if w.title == "Four colours")
        check("not itself", all("hub" != w.title for w in T.list), T.list)
        aim(1, 0.5, (23 * (2.05 + 1.95 * n) + 60) / 540)           # touches it in the list
        yield from wait()
        check("it's pointed at from the couch", s.hands[1].on is not None and s.hands[1].on[0] is T.screen)
        head.trigger[1] = 1.0
        yield from wait()
        head.trigger[1] = 0.0
        until = v.time + 5
        while T.texture is None and v.time < until:
            yield
        check("it's on", T.shown is not None and T.size == (640, 360), (T.shown, T.said))
        if T.shown is None:
            return
        T.open = False
        yield from wait(20)
        check("its light's in the room", T.light.min() > 0.05 and T.light[0] > T.light[2], T.light)
        v.shot("hub_tv_on")
        yield
        # with keys
        T.choose("retro")
        T.play()
        check("it's remembered", tv.TV(h.sound).modes == {"Four colours": "retro"}, tv.TV(h.sound).modes)
        until = v.time + 10
        while (T._held or T.time - T._since < 0.6) and v.time < until:
            yield
        check("the controllers are the program's", T.playing and s.lend and T.player.front, T.said)
        at = h.at
        head.stick[0], head.buttons[1] = (0.0, 1.0), {"first"}
        yield from wait(6)
        check("arrow and key held", T.player.held == {"up", "x"}, T.player.held)
        head.stick[0], head.stick[1], head.buttons[1] = (0.0, 0.0), (1.0, 0.0), set()
        yield from wait(6)
        head.stick[1] = (0.0, 0.0)
        check("nobody has stood up, or turned", h.at == at and h.couch and abs(h.yaw - 180.0) < 0.01, (h.at, h.yaw))
        # with a hand
        T.choose("hand")
        aim(1, 0.75, 0.25)
        yield from wait(6)
        check("it's pointed at", T.at is not None and math.dist(T.at, (0.75, 0.25)) < 0.01, T.at)
        v.shot("hub_tv_hand")
        yield
        head.trigger[1] = 1.0
        yield from wait()
        head.trigger[1] = 0.0
        yield from wait()
        # as a gamepad
        T.pad = None
        sys.modules["vgamepad"] = None
        T.choose("pad")
        check("no gamepad without its package, and it says so", T.mode == "hand" and "vgamepad" in T.said, T.said)
        sys.modules["vgamepad"] = types.SimpleNamespace(VX360Gamepad=Toy, XUSB_BUTTON=Toy.Names())
        T.choose("pad")
        head.stick[0], head.buttons[0], head.trigger[0] = (0.5, 1.0), {"second"}, 1.0
        yield from wait(6)
        toy = T.pad.pad
        check("its gamepad is what the hands are", toy.held == {"XUSB_GAMEPAD_Y"} and toy.left[1] > 0.95 and
              toy.lt > 0.95, vars(toy))
        head.stick[0], head.buttons[0], head.trigger[0] = (0.0, 0.0), {"menu", "first"}, 0.0     # Menu + X
        yield from wait()
        head.buttons[0] = set()
        yield from wait(12)
        check("the controllers are back", not T.playing and not s.lend and not toy.held and not h.menu_open)
        check("and it's still on", T.texture is not None and s.more == [T.bar])
        # it ends
        told = said()
        for w in (["down 265", "down 88"], ["up 265", "up 88"]):
            check("it was told", set(w) <= set(told), told)
        click = [q.split() for q in told if q.startswith("press 0")]
        check("and clicked where it was pointed at", len(click) == 1 and
              math.dist((int(click[0][2]), int(click[0][3])), (479, 89)) < 6, told)
        other.terminate()
        until = v.time + 5
        while T.shown is not None and v.time < until:
            yield
        check("it's closed: the TV's off, and says why", T.shown is None and T.open and "closed" in T.said, T.said)
        head.stick[0] = (0.0, 1.0)
        yield from wait(3)
        head.stick[0] = (0.0, 0.0)
        check("up from the couch", not h.couch and h.house.inside(*h.at), h.at)

    script, over = play(), []

    def step(f):
        if next(script, over) is over:
            over.append(1)
    v.until(lambda: bool(over), 90, "played with the TV", step)
    other.kill()
    sys.modules.pop("vgamepad", None)
    v.close()


def _another(folder, files=()):
    """Somebody else's end: a Meet with a folder of its own, and no house round it."""
    from andopy_gui.hub import meet
    from andopy_gui import pieces
    for name, text in dict(files).items():
        with open(os.path.join(folder, name + ".py"), "w") as f:
            f.write(text)
    return meet.Meet(worlds.Shelf(folder, fill=False), pieces.Shelf(os.path.join(folder, "pieces")))


def test_friends_in_the_hub():
    """Somebody comes to your house: they're seen as they are, hands and all, they talk, and they give you something."""
    from andopy_gui import net
    from andopy_gui.hub import meet
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    v = Visit({"talk": TALK})
    h, theirs = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    m, o = h.meet, _another(theirs)
    m.open(net.host(meet.GAME, "Wren", meet.SEATS))
    v.until(lambda: m.on, 10, "the room's open")
    port = m.room.addresses[0].rsplit(":", 1)[1] if ":" in m.room.addresses[0] else str(net.PORT)
    o.open(net.join(meet.GAME, "Ada", "127.0.0.1:" + port))
    at = [0.0, 1.0]
    hand = [[250, 1900, 300, 0, 0, 0, 1000, 2], None]

    def step(f, here=lambda: ["at", "hall", [int(at[0] * 1000), 0, int(at[1] * 1000)],
                              [[0, 1650, 0, 0, 0, 0, 1000], *hand], False]):
        o.step(min(f.dt, 0.05), here())
    v.until(lambda: m.there("hall") and m.there("hall")[0].who.rows(), 60, "somebody's here, and made", step)
    q = m.there("hall")[0]
    check("by their name", q.name == "Ada" and any("Ada is here" == n[0] for n in m.notes), (q.name, m.notes))
    h.at, h.yaw = (0.0, -1.6), 0.0
    v.until(lambda: math.dist(q.at, (0, 0, 1.0)) < 0.02, 5, "where they are", step)
    n = [0]
    v.until(lambda: n.__setitem__(0, n[0] + 1) or n[0] > 10, 60, step=step)
    who = q.who
    got = (who.matrix @ who.who.hand(who.pose, "l")[:, 3])[:3]
    k = who.who.eye[1]
    check("with their hand up", got[1] > 1.6 * k / 1.65 and got[0] > 0.05, got)
    check("and their eyes where they say", np.linalg.norm((who.matrix @ (*who.who.eye, 1))[:3] - (0, 1.65, 1.0)) < 0.1)
    check("they've been told where you are, too", o.there("hall") and math.dist(
        o.there("hall")[0].head, h.head()) < 0.1, (o.friends, h.head()))
    check("and what's behind your portals", o.doors and [d.title for d in o.doors] == [
        w.title for w in h.shelf.worlds] and o.doors[0].mine is None, o.doors)
    o.say("Look at \nthis")
    v.until(lambda: q.words == "Look at this", 5, "they say something", step)
    v.shot("hub_friend")
    # what nobody's program ought to say
    was = q.where, dict(q.who.now), len(m.gifts)
    row = [[0, 1650, 0, 0, 0, 0, 1000], None, None]
    for bad in (None, 7, [], ["at"], ["at", 5, [0, 0, 0], row, False], ["at", "hall", [10 ** 9, 0, 0], row, False],
                ["at", "hall", [0, 0, 0], [[9999, 0, 0, 0, 0, 0, 1000], None, None], False],
                ["at", "hall", [0, 0, 0], row, 3], ["who", {"people": "../x"}, {}], ["who", q.who.now, {"hat": "x"}],
                ["say", 5], ["piece", "gift", "abcdef0123", 0, 1, "AAAA"],
                ["piece", "gift", "abcdef0123", 0, 9 ** 9, ""],
                ["doors", [["x", "y", "world", "abcdef0123"]]], ["picture", "abcdef0123", 9, 9, "AAAA"], ["_begin"],
                {"a": 1}):
        o.room.send(bad)
    n[0] = 0
    v.until(lambda: n.__setitem__(0, n[0] + 1) or n[0] > 30, 60, step=step)
    check("nonsense changes nothing", (q.where, q.who.now, len(m.gifts)) == was and m.on and m.doors is None and
          q.words == "Look at this", (q.where, q.who.now, m.gifts, m.doors))
    # a piece of theirs, to keep
    p = clay.Piece("tin cup", {"tin": ("metal", (0.6, 0.6, 0.65))})
    p.part("cup").box((0, 0, 0), (0.1, 0.1, 0.1), "tin")
    o.made.keep(p, "Ada")
    o.give(0, "tin cup")
    v.until(lambda: m.gifts, 20, "they've something for you", step)
    check("it isn't yours till you say so", m.gifts[0][:2] == ("Ada", "tin cup") and not h.shop.shelf.names, m.gifts)
    h.menu_open = h.friends = True
    v.until(lambda: n.__setitem__(0, n[0] + 1) or n[0] > 40, 60, step=step)
    v.shot("hub_friends_window")
    h.menu_open = False
    check("then it is", h.shop.shelf.take_in(m.gifts.pop()[2])[0] == "tin cup")
    # into the armoury, where they aren't
    h._in()
    v.until(lambda: o.friends[0].where == "armoury", 10, "you've gone in there", step)
    check("so nobody's to be seen", not m.rows("armoury") and m.rows("hall"))
    h._out()
    o.leave()
    v.until(lambda: not m.friends, 40, "they've gone home", step)
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


def test_movie_night():
    """What's on your TV, friends see; and a friend's window is on the big screen, once you've said it may be."""
    from andopy_gui import net, programs
    from andopy_gui.hub import meet, playhall, shown
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="", pace="450")
    v = Visit({"talk": TALK}, vr_=False)
    h, theirs, T = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-"), v.hub.tv
    other = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "pc", "other.py"), "Four colours"],
                             stdout=subprocess.DEVNULL)
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    m, o = h.meet, _another(theirs)
    m.open(net.host(meet.GAME, "Wren", meet.SEATS))
    v.until(lambda: m.on, 10, "the room's open")
    check("at what was let out last time", m.screens.most == 450_000, m.screens.most)
    net.settings()["pace"] = "lots"
    o.open(net.host(meet.GAME, "Ada", meet.SEATS))
    check("or as it comes", o.screens.most == shown.MOST, o.screens.most)
    port = m.room.addresses[0].rsplit(":", 1)[1] if ":" in m.room.addresses[0] else str(net.PORT)
    o.open(net.join(meet.GAME, "Ada", "127.0.0.1:" + port))
    at = [8.85, -5.5]

    def step(f):
        o.step(min(f.dt, 0.05), ["at", "hall", [int(at[0] * 1000), 0, int(at[1] * 1000)],
                                 [[0, 1650, 0, 0, 0, 0, 1000], None, None], False])
    v.until(lambda: m.there("hall") and any(w.title == "Four colours" for w in programs.windows()), 60, "both", step)
    window = next(w for w in programs.windows() if w.title == "Four colours")
    n = [0]

    def wait(frames):
        n[0] = 0
        v.until(lambda: n.__setitem__(0, n[0] + 1) or n[0] > frames, 60, step=step)

    def colours(reel):
        a = reel.picture()[1].astype(int)
        high, wide = a.shape[:2]
        some = [a[int(high * y), int(wide * x)] for y, x in ((0.25, 0.25), (0.25, 0.75), (0.75, 0.25), (0.75, 0.75))]
        return max(abs(c - w).max() for c, w in zip(some, ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0))))
    h.at, h.yaw = (8.85, -4.4), 180.0
    T.show(window)
    wait(20)
    check("nobody sees your TV till you say so", not o.screens.reels and T.friends and not T.shared)
    T.shared = True
    v.until(lambda: "tv" in o.screens.reels and o.film("tv").count, 20, "they do now", step)
    check("as it is", o.film("tv").picture()[1].shape == (360, 640, 3) and colours(o.film("tv")) < 12,
          colours(o.film("tv")))
    wait(20)
    was = m.screens.sent
    wait(40)
    check("what stays the same isn't sent again", m.screens.sent - was < 3000, m.screens.sent - was)
    at[1] = 9.0
    v.until(lambda: not m.screens.to["tv"], 10, "too far off to see it", step)
    T.shared = False
    v.until(lambda: "tv" not in o.screens.reels, 10, "it's yours alone again", step)
    # theirs, on the big screen
    o.put_up(window)
    v.until(lambda: m.asks == [1], 10, "they ask", step)
    wait(10)
    check("and have to wait for it", not o.screens.shows and "hall" not in m.screens.reels)
    h.menu_open = h.friends = True
    wait(5)
    v.flat("hub_big_screen_asked")
    h.menu_open = False
    m.throttle(300_000)
    m.allow(1)
    v.until(lambda: "hall" in m.screens.reels and m.film("hall").count, 20, "it's up", step)
    check("theirs, as it is", colours(m.film("hall")) < 12 and h.fun.film is m.film("hall"))
    check("and no faster than you've said", o.screens.most == 300_000)
    v.until(lambda: h.fun.on or h.fun.enter((playhall.X0 + 8.0, playhall.UP + 0.02, -14.0), h.view) or h.fun.on, 20)
    p = h.fun.hall.screen[:3, 3]
    h.at = (float(p[0]) - 9.0, float(p[2]))
    h.fun.leave()
    h.fun.enter((h.at[0], playhall.UP + 0.02, h.at[1]), h.view)
    h.yaw, h.pitch = 90.0, 14.0
    wait(20)
    v.flat("hub_big_screen")
    # nobody else's is believed, and rubbish is only that
    r = m.film("hall")
    count = r.count
    for bad in (b"", b"\x01", b"\x01\x01\x00\x01" + b"rubbish" * 20, b"\x01\x09\x00\x01xxxxxxxxxxxx",
                b"\x02\x01\x00\x00\xff\xff\xff\xffxxxx", b"\x07\x01\x00\x00zzzzzzz", b"\x01\x00\x00\x01zzzzzzzzzzz"):
        o.room.send(bad, to=0)
    for bad in (["on", "hall", True], ["yours", 5], ["seen", "hall", "x"], ["seen", 3, 3], ["show?", 1, 2, 3]):
        o.room.send(bad)
    wait(20)
    check("rubbish changes nothing", m.on and r.count == count and m.film("hall") is r and m.sharer == 1)
    m.clear()
    v.until(lambda: not o.screens.shows and o.wish is None, 10, "you've taken it down", step)
    check("and there's the poster again", h.fun.film is None or m.film("hall") is None)
    # sound, without a window: what a program plays, as numbers
    wait(6)                                              # (they've heard that there's nothing on it)
    o.screens.watch("hall", 0)
    reel = o.film("hall")

    class Tune:                                          # (it goes on and on, as fast as it's played: they hear it from
        on, given, began = True, 0, time.monotonic()     # when they're near, and on a slow computer that's a while)

        def picture(self):
            return 0, None

        def sound(self):
            n = 480 if self.given < (time.monotonic() - self.began) * shown.RATE else 0
            self.given += n
            return np.sin(np.arange(self.given - n, self.given) * 0.1).astype(np.float32) * 0.5
    got = []
    m.screens.shows["hall"], at[0] = shown.Reel(0), playhall.X0 + 3.0
    tune = Tune()
    m.screens.shows["hall"].sound, m.screens.shows["hall"].picture = tune.sound, tune.picture
    m.screens._go.set()
    v.until(lambda: got.append(reel.sound()) or sum(map(len, got)) > 6000, 20, "it's heard", step)
    a = np.concatenate(got)
    check("and it's the tune", abs(np.abs(a).max() - 0.5) < 0.05 and abs(np.abs(np.fft.rfft(a[:4800])).argmax()
                                                                         - 0.1 / 2 / np.pi * 4800) < 2)
    del m.screens.shows["hall"]
    other.terminate()
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


def test_a_slow_line():
    """A friend whose line's slow gets fewer pictures, not old ones; and nobody gets more than there is for all."""
    from andopy_gui.hub import shown

    class Room:
        state, late, rate = "open", 0.0, 1e9

        def __init__(self):
            self.line, self.free, self.said = [], 0.0, {}

        def waiting(self, who):
            return 0

        def send(self, data, to=None):
            now = time.monotonic()
            self.free = max(self.free, now) + len(data) / self.rate
            self.line.append((self.free + 0.02, to, len(data), shown.HEAD.unpack_from(data)))
            self.said[to] = self.said.get(to, 0) + len(data)

    class Noise:
        on, n, rng = True, 0, np.random.default_rng(3)

        def __init__(self):
            self.some = [self.rng.integers(0, 256, (240, 400, 3), np.uint8) for _ in range(4)]

        def picture(self):
            self.n = int(time.monotonic() * 30)
            return self.n, self.some[self.n % 4]

        def sound(self):
            return np.zeros(0, np.float32)

    def run(rate, to, most, seconds=3.0):
        s, room = shown.Screens(most), Room()
        room.rate = rate
        s.enter(room)
        s.to["tv"], s.shows["tv"] = to, Noise()
        s._start()
        end, ages = time.monotonic() + seconds, []
        while time.monotonic() < end:
            now = time.monotonic()
            for q in [q for q in room.line if q[0] < now]:
                room.line.remove(q)
                s.seen(q[1], "tv", q[3][2])
            ages.append(max([0.0] + [q[0] - now for q in room.line]))
            time.sleep(0.005)
        s._stop = True
        return sum(room.said.values()) / seconds, max(ages[len(ages) // 2:]), len(room.said)
    import andopy_film
    andopy_film._load()                                  # (the first time it's built)
    rate, _, n = run(1e9, {1, 2, 3}, 600_000)
    check("no more goes out than there is for all", 200_000 < rate < 800_000 and n == 3, rate)
    rate, age, _ = run(100_000, {1}, 2_000_000, 6.0)
    check("a slow line's used", 40_000 < rate < 200_000, rate)
    print(f"    a slow line: {rate / 1000:.0f} KB a second, and what's on it is {age:.1f} s behind")
    check("and isn't filled with old pictures", age < 2.0, age)


def test_in_a_friends_hub():
    """You go to somebody's: it's their portals you see, with their pictures; those of worlds you have too are open."""
    from andopy_gui import net
    from andopy_gui.hub import meet
    from procibattle import pngio
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    v = Visit({"talk": TALK, "mine": TALK.replace("Talk", "Mine")}, vr_=False)
    h, theirs = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    many = {f"w{i}": CUBE.replace("Cube:", f"World {i}:") % 5 for i in range(9)}
    m, o = h.meet, _another(theirs, {"talk": TALK, **many})
    pic = np.zeros((400, 640, 3), np.uint8)
    pic[:, :320], pic[200:, :, 2] = (200, 60, 20), 240
    pngio.write_png(next(w for w in o.shelf.worlds if w.name == "w0").picture, pic)
    o.open(net.host(meet.GAME, "Ada", meet.SEATS))
    until = time.time() + 10
    while not o.on and time.time() < until:
        o.step(0.01)
        time.sleep(0.01)
    port = o.room.addresses[0].rsplit(":", 1)[1] if ":" in o.room.addresses[0] else str(net.PORT)
    m.open(net.join(meet.GAME, "Wren", "127.0.0.1:" + port))

    def step(f):
        o.step(min(f.dt, 0.05), ["at", "hall", [0, 0, 2500], [[0, 1650, 0, 0, 1000, 0, 0], None, None], False])
    v.until(lambda: m.doors is not None and any(d.pixels is not None for d in m.doors), 60, "their portals", step)
    v.until(lambda: h.mode == "house" and not m.changed and h.shut == 0 and len(h.place.worlds) == 10, 60,
            "in a house that's big enough", step)
    d = next(d for d in m.doors if d.title == "World 0")
    a = d.pixels.astype(int)
    check("with a picture of what's there", a.shape == (200, 320, 3) and abs(a[20, 20] - (200, 60, 20)).max() < 5
          and abs(a[180, 300] - (0, 0, 240)).max() < 5 and h.place.pictures[d.name][1] is not None, a.shape)
    n = [w.name for w in h.worlds].index(d.name)
    h.go(d, h.house.arches[n])
    check("one you haven't got stays shut", h.mode == "house" and "Only Ada" in m.notes[-1][0], m.notes)
    v.until(lambda: m.there("hall") and m.there("hall")[0].who.rows(), 60, "and there they are", step)
    h.at, h.yaw = (0.0, -0.5), 0.0
    v.flat("hub_in_a_friends")
    t = next(d for d in m.doors if d.mine is not None)
    check("one you have is yours", t.mine.path == os.path.join(v.folder, "talk.py"))
    h.go(t, h.house.arches[0])
    v.until(lambda: o.friends[1].where == f"in {t.title}", 20, "it's open, and they know where you are", step)
    v.until(lambda: h.mode == "house", 30, "you're back", step)
    o.leave()
    v.until(lambda: m.doors is None, 40, "they've shut the house", step)
    v.until(lambda: [w.name for w in h.place.worlds] == [w.name for w in h.shelf.worlds], 10, "and yours are there")
    check("you were told", any("Ada" in q[0] or "host" in q[0].lower() for q in m.notes), m.notes)
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


def test_through_a_portal_together():
    """Each runs the world on their own device: the host's opens a room by itself, and the guest's goes into it."""
    from andopy_gui import net
    from andopy_gui.hub import meet
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    v = Visit({"table": LOBBY, "talk": TALK}, vr_=False)
    h, theirs = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    m, o = h.meet, _another(theirs, {"table": LOBBY})
    o.open(net.host(meet.GAME, "Ada", meet.SEATS))
    until = time.time() + 10
    while not o.on and time.time() < until:
        o.step(0.01)
        time.sleep(0.01)
    port = o.room.addresses[0].rsplit(":", 1)[1] if ":" in o.room.addresses[0] else str(net.PORT)
    m.open(net.join(meet.GAME, "Wren", "127.0.0.1:" + port))
    where = ["hall"]

    def step(f):
        o.step(min(f.dt, 0.05), ["at", where[0], [0, 0, 2500], [[0, 1650, 0, 0, 1000, 0, 0], None, None], False])
    v.until(lambda: m.doors and h.shut == 0 and h.mode == "house" and not m.changed, 60, "their portals", step)
    d = next(d for d in m.doors if d.title == "Table")
    h._to(d)
    v.until(lambda: m.world and o.friends[1].world == m.world, 20, "you're in there first", step)
    check("nobody has a game for you yet", m.play is None and m.link is not None)
    w, went = next(w for w in o.shelf.worlds if w.name == "table"), os.path.join(theirs, "went")
    run = worlds.Run(w, False, friends=True, args=(went,))
    o.gone(w, run.folder)
    where[0] = "away"
    v.until(lambda: m.play is not None, 40, "the host's game is open", step)
    m.say("Hello from Wren")
    for bad in (["in", 5], ["in", "../x"], ["game", w.mark, 7, "", ""], ["game", w.mark, 10 ** 6, "", "", True],
                ["game", w.mark, 80, "a b", "", True], ["game", 5, 80, "", "", True]):
        was = m.play, o.friends[1].world
        o.room.send(bad)
        m.room.send(bad)
    v.until(lambda: h.mode == "house" and run.over, 60, "both have been played", step)
    check("nonsense changes nothing", (was[0] is None or m.play in (None, was[0])) and m.on and o.on, m.play)
    said = [open(q).read() for q in (went, os.path.join(v.folder, "table.py.went"))]
    names = str(["Ada", "Wren"])
    check("the host waited, and you came", "to the lobby, for Wren" in said[0] and f"together True {names}" in said[0],
          said)
    check("you were taken there", "to the lobby, for Ada" in said[1] and f"together False {names}" in said[1], said)
    check("what's said is heard in the other's game", "heard Wren: Hello from Wren" in said[0] and
          "heard Ada: I am at the table" in said[1], said)
    o.home()
    v.until(lambda: not o.friends[1].world and not m.friends[0].world and m.play is None, 10, "both are back", step)
    run.close()
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


def test_asked_over():
    """You ask a friend to your home, and they're there with you; then you're in theirs, till they go."""
    from types import SimpleNamespace as Some

    from andopy_gui import net
    from andopy_gui.homes import company, shelf
    from andopy_gui.hub import meet
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    v = Visit({"talk": TALK}, vr_=False)
    h, theirs = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    m, o = h.meet, _another(theirs)
    m.open(net.host(meet.GAME, "Wren", meet.SEATS))
    v.until(lambda: m.on, 10, "the room's open")
    port = m.room.addresses[0].rsplit(":", 1)[1] if ":" in m.room.addresses[0] else str(net.PORT)
    o.open(net.join(meet.GAME, "Ada", "127.0.0.1:" + port))
    houses = {}
    there = Some(stage=None, strays=None, on=None, yaw=0.0, pitch=0.0, plots={}, houses=houses, shelf=company.Theirs(),
                 walker=Some(at=np.array((0.0, 0.0, 9.0))), builder=Some(busy=False), _house=houses.get,
                 head=lambda: np.array((0.0, 1.65, 9.0)), say=lambda *a: None, sound=lambda *a: None,
                 arrive=houses.__setitem__, at_hour=lambda h: None)
    some = []

    def step(f):
        o.step(min(f.dt, 0.05), ["at", "hall", [0, 0, 2500], [[0, 1650, 0, 0, 1000, 0, 0], None, None], False])
        for q in some:
            q.step(min(f.dt, 0.05))
    v.until(lambda: m.friends and o.friends, 20, "a friend", step)
    m.ask_over(1)
    v.until(lambda: 0 in o.invites, 90, "you go home, and they're asked", step)
    v.until(lambda: h.mode == "away", 10, "it's a world, and no page of words", step)
    check("where you are", h.world.title == "Your home" and o.friends[0].where == "at home" and not o.friends[0].world,
          o.friends[0].where)
    o.visit_them(0)
    ada = company.Company(there, o.visit)
    some.append(ada)
    v.until(lambda: ada.ready and ada.there, 60, "they're with you", step)
    check("there's your cottage", houses and houses[0].name == "cottage" and ada.there[0].name == "Wren", houses)
    o.say("Nice place")
    v.until(lambda: any("Nice place" in n[0] for n in m.notes), 10, "the hub's words go on", step)
    h.run.child.terminate()
    v.until(lambda: h.mode == "house" and ada.lost and not ada.room, 60, "you're back, and it's shut", step)
    check("nobody's asked any more", not m.over)
    some.clear()
    # and to hers
    houses.clear()
    houses[0] = shelf.cottage("gull cottage")
    there.shelf.homes[0] = "gull cottage"
    ada = company.Company(there)
    ada.room = net.host(company.GAME, "Ada", company.SEATS, find=False)
    some.append(ada)
    v.until(ada.details, 10, "hers is open", step)
    o.room.send(["home", ada.details()], to=0)
    v.until(lambda: 1 in m.invites, 10, "she asks you", step)
    for bad in (["home", 5], ["home", [["a b"], 1, "", "x"]], ["home", [[], 1, "", None]]):
        o.room.send(bad, to=0)
    v.until(lambda: 1 not in m.invites, 10, "(nonsense is no invitation)", step)
    o.room.send(["home", ada.details()], to=0)
    v.until(lambda: 1 in m.invites, 10, "she asks you again", step)
    m.visit_them(1)
    v.until(lambda: ada.there, 90, "you're there", step)
    v.until(lambda: h.mode == "away", 10, "the hub waits", step)
    check("at hers", o.friends[0].where == "at Ada's home", o.friends[0].where)
    ada.close()
    v.until(lambda: h.mode == "house", 60, "she's gone, and you're in the hub", step)
    check("before the arch", math.dist(h.at, house.HOME.matrix[[0, 2], 3]) < 2.0 and h.report is None and m.on,
          (h.at, h.report))
    check("your own home's as it was", not os.path.exists(os.path.join(v.folder, "homes", "gull_cottage.py")))
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


class Mouth:
    """A microphone with somebody at it: a note while they talk, and otherwise a quiet room."""

    def __init__(self):
        self.talks, self.closed, self.t = False, False, time.monotonic()
        self.n = 0

    def read(self):
        k = int((time.monotonic() - self.t) * 16000) - self.n
        t = np.arange(self.n, self.n + k) / 16000
        self.n += k
        a = 0.3 * np.sin(t * 440 * 2 * np.pi) if self.talks else np.random.default_rng(self.n).normal(0, 0.001, k)
        return a.astype(np.float32).tobytes()

    def close(self):
        self.closed = True


def test_voices():
    """Friends talk: only once they've said so, only while there's something to hear, and from where they are."""
    from andopy_gui import net
    from andopy_gui.hub import meet, voice
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    v = Visit({"talk": TALK}, vr_=False)
    h, theirs = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    m, o, mouth = h.meet, _another(theirs), Mouth()
    o.voices._make = lambda: mouth
    m.open(net.host(meet.GAME, "Wren", meet.SEATS))
    v.until(lambda: m.on, 10, "the room's open")
    port = m.room.addresses[0].rsplit(":", 1)[1] if ":" in m.room.addresses[0] else str(net.PORT)
    o.voices.listen(True)
    check("nobody listens before there's a room", not o.voices.mic)
    o.open(net.join(meet.GAME, "Ada", "127.0.0.1:" + port))
    n = [0]

    def step(f):
        n[0] += 1
        o.step(min(f.dt, 0.05), ["at", "hall", [0, 0, 1000], [[0, 1650, 0, 0, 0, 0, 1000], None, None], False])
    v.until(lambda: m.there("hall"), 60, "somebody's here", step)
    check("nor till you say so", not o.voices.mic and not m.voices.mic)
    mouth.t, mouth.n = time.monotonic(), 0
    o.voices.listen(True)
    end = time.monotonic() + 1.5
    v.until(lambda: time.monotonic() > end, 10, step=step)
    check("a quiet room isn't sent", o.voices.mic and o.voices.sent == 0, o.voices.sent)

    def heard(since):                                    # (not talks(): that's by now, and a frame may take longer)
        return 1 in m.voices.people and m.voices.people[1].last > since
    mouth.talks, now = True, time.monotonic()
    v.until(lambda: heard(now), 10, "they're heard", step)
    now, had = time.monotonic(), o.voices.sent
    v.until(lambda: time.monotonic() > now + 2.0, 10, step=step)
    much = (o.voices.sent - had) / (time.monotonic() - now)          # (the last frame may have been a long one)
    q = m.voices.people[1]
    check("at 8 KB a second", 6000 < much < 11000, much)
    check("from where they are", q.at is not None and math.dist(q.at, m.friends[1].head) < 0.2 and
          q.speaker is not None and q.speaker.voice._spot is not None, q.at)
    h.menu_open = h.friends = True
    end = n[0] + 10
    v.until(lambda: n[0] > end, 30, step=step)
    v.flat("hub_voices")
    h.menu_open = False
    m.voices.mute(1, True)
    time.sleep(0.4)
    end = n[0] + 10
    v.until(lambda: n[0] > end, 30, step=step)
    check("not if you'd rather not", not m.voices.talks(1) and m.voices.muted(1))
    m.voices.mute(1, False)
    for bad in (b"\x03", b"\x03\x00\x00\x00", b"\x03\x00\x00\x00" + b"x" * 5000,
                b"\x03\x00\x00\x00\xff\xff\xff\xff\xff"):
        o.room.send(bad)
    for _ in range(300):                                 # (more than anybody could say)
        o.room.send(voice.HEAD.pack(voice.VOICE, 0, 0) + b"\0" * 324)
    end = n[0] + 20
    v.until(lambda: n[0] > end, 30, step=step)
    check("nonsense does nothing", m.on and o.on and q.speaker.queued < 0.6, q.speaker.queued)
    now = time.monotonic()
    v.until(lambda: heard(now), 10, "heard again", step)
    now = time.monotonic()
    m.world = "x"                                        # (as if you were in a game)
    v.until(lambda: q.at is None and heard(now), 10, "wherever you are, beside you then", step)
    m.world = ""
    mouth.talks = False
    v.until(lambda: not m.voices.talks(1), 10, "they've stopped", step)
    o.leave()
    v.until(lambda: mouth.closed and not o.voices.mic and not m.voices.people, 40, "the microphone's off", step)

    def none():
        raise OSError("nothing's plugged in")
    m.voices._make = none
    m.voices.listen(True)
    v.until(lambda: any("no microphone" in q[0] for q in m.notes) and not m.voices.mic, 10, "you're told there's none")
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


def test_a_world_thats_lent():
    """A portal of the host's that you've no world for: theirs comes, and is run only once you've said yes."""
    from andopy_gui import net, pieces
    from andopy_gui.hub import lent, meet
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    v = Visit({"mine": TALK.replace("Talk", "Mine")}, vr_=False)
    h, theirs = v.hub, tempfile.mkdtemp(prefix="andopy-theirs-")
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    ran = os.path.join(theirs, "ran")
    left = f"\nopen({ran!r}, 'a').write('x')\n"
    m, o = h.meet, _another(theirs, {"talk": TALK + left, "more": TALK.replace("Talk", "More") + left})
    o.open(net.host(meet.GAME, "Ada", meet.SEATS))
    until = time.time() + 10
    while not o.on and time.time() < until:
        o.step(0.01)
        time.sleep(0.01)
    port = o.room.addresses[0].rsplit(":", 1)[1] if ":" in o.room.addresses[0] else str(net.PORT)
    m.open(net.join(meet.GAME, "Wren", "127.0.0.1:" + port))

    def step(f):
        o.step(min(f.dt, 0.05), ["at", "hall", [0, 0, 2500], [[0, 1650, 0, 0, 1000, 0, 0], None, None], False])
    v.until(lambda: m.doors and h.shut == 0 and h.mode == "house" and not m.changed, 60, "their portals", step)
    door = {d.name: d for d in m.doors}
    talk, more = (next(d for d in door.values() if d.title == t) for t in ("Talk", "More"))
    h._to(talk)
    check("they don't lend, to begin with", not m.lends and "Only Ada" in m.notes[-1][0] and h.mode == "house", m.notes)
    o.room.send(["world", talk.mark, 0, 1, "AAAA"])      # (nobody asked)
    o.lend(True)
    v.until(lambda: m.lends, 10, "now they do", step)
    check("nothing comes that wasn't asked for", m.offer is None)
    h._to(talk)
    v.until(lambda: m.offer is not None and h.menu_open, 20, "it's here, to say yes or no to", step)
    v.flat("hub_lent")
    check("it isn't run, nor kept", not os.path.exists(ran) and not os.path.exists(m.box.folder) and h.mode == "house")
    m.offer, h.menu_open = None, False                   # (no, thanks)
    time.sleep(2.0)
    h._to(talk)
    v.until(lambda: m.offer is not None, 20, "asked for again", step)
    m.take(always=True)
    v.until(lambda: h.mode != "house", 10, "yes: in you go", step)
    v.until(lambda: h.mode == "house" and os.path.exists(ran), 40, "and it was run", step)
    check("kept apart from your own", talk.mine.path.startswith(os.path.join(v.folder, ".friends")) and
          [w.name for w in h.shelf.worlds] == ["mine"], talk.mine.path)
    v.until(lambda: h.report == "says" and h.run.over, 20, "what it says is on its page", step)
    h._told()
    h.menu_open = False
    h._to(more)
    check("nor kept waiting", m._asked is more)
    v.until(lambda: more.mine is not None, 20, "the next isn't asked about", step)
    v.until(lambda: h.report == "says" and h.run.over, 40, "and it's been run", step)
    h._told()
    # what isn't what it says
    w = o.shelf.worlds[0]
    good = lent.pack(w, "Ada")
    check("one that's as it was", lent.Lent(good, w.mark).known)
    import json
    import zlib
    d = json.loads(zlib.decompress(good))
    for k, bad in {"text": d["text"] + " ", "name": "../x", "by": "Wren", "key": "0" * 64, "mark": "0" * 128}.items():
        try:
            it = {**d, k: bad}
            lent.Lent(zlib.compress(json.dumps(it).encode()), worlds._mark(it["text"]))
            check(f"another {k}", False)
        except ValueError:
            pass
    with open(more.mine.path, "a") as f:
        f.write("# more\n")
    check("one that has changed since isn't the same", m.box.find(more.mark) is None)
    lent.forget(pieces.me()[1])
    o.close()
    v.close()
    shutil.rmtree(theirs, ignore_errors=True)


class Toy:
    """What the vgamepad package has, without a gamepad."""

    class Names:
        def __getattr__(self, name):
            return name

    def __init__(self):
        self.held, self.left, self.right, self.lt, self.rt = set(), None, None, 0.0, 0.0

    def press_button(self, button):
        self.held.add(button)

    def release_button(self, button):
        self.held.discard(button)

    def left_joystick_float(self, x_value_float, y_value_float):
        self.left = x_value_float, y_value_float

    def right_joystick_float(self, x_value_float, y_value_float):
        self.right = x_value_float, y_value_float

    def left_trigger_float(self, value_float):
        self.lt = value_float

    def right_trigger_float(self, value_float):
        self.rt = value_float

    def update(self):
        pass


def test_the_mirror():
    v = Visit({"talk": TALK})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    h.at, h.yaw = (-9.2, 0.0), 270.0
    v.heads[-1].grip = [vr.Pose((-0.35, 0.05, -0.4), vr.turned(tilt=40)), vr.Pose((0.25, -0.35, -0.35))]
    v.until(lambda: h.me.pose is not None and len(h.me.rows()) == 3, 30, "somebody's in it")
    s, me = vr.stage(v.view), h.me

    def hand(i):
        """Where one's own is, and theirs."""
        W = np.array(s.world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        return (W @ (*s.hands[i].grip.p, 1))[:3], (me.matrix @ me.who.hand(me.pose, "lr"[i])[:, 3])[:3]

    def near(i):
        want, got = hand(i)
        return np.linalg.norm(want - got) < 0.06
    v.until(lambda: near(0) and near(1), 10, "their hands come up")      # (they may be there before the headset's are)
    at = me.matrix @ (*me.who.eye, 1)
    check("your eyes are theirs", np.linalg.norm(at[:3] - h.head()) < 0.12, (at, h.head()))
    for i, side in enumerate("lr"):
        check(f"so's your hand ({side})", near(i), hand(i))
    check("the choosing's beside it", s.more == [h.card])
    v.shot("hub_mirror")
    was = s._wears
    me.choose(people="aumbrel", role="officer", looks=3)
    v.until(lambda: me._made == me.now, 30, "somebody else")
    check("it's kept", vr.settings()["avatar"]["people"] == "aumbrel" and s._wears != was, s._wears)
    v.heads[-1].head = vr.Pose((0.0, -0.5, 0.0))
    v.until(lambda: h.head()[1] < 1.2, 5, "down you go")
    v.until(lambda: h.shut == 0, 5)
    feet = [(me.matrix @ (*me.who.joint(me.pose, "foot." + q), 1))[1] for q in "lr"]
    check("they crouch, on their feet", max(feet) < 0.25 and min(feet) > -0.02, feet)
    v.shot("hub_mirror_low")
    h.at = (0.0, 0.0)
    v.until(lambda: True, 5)
    check("away from there it's gone", h.card not in s.more)
    v.close()


def test_blinking_about():
    """In the house, to where the left hand points."""
    v = Visit({"talk": TALK})
    h, s, p = v.hub, vr.stage(v.view), v.heads[-1]
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    vr.settings()["blink"] = True
    p.grip = p.aim = [vr.Pose((-0.2, -0.3, -0.3), vr.turned(tilt=-45)), vr.Pose((0.2, -0.5, -0.2))]
    p.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(tilt=-35))
    p.stick[0] = (0.0, 1.0)
    v.until(lambda: s.blink.aims and s.blink.spot is not None, 10, "an arc")
    v.shot("hub_blink")
    was, by = tuple(h.at), s.world.origin[:3, :3] @ s.blink.spot
    p.stick[0] = (0.0, 0.0)
    v.until(lambda: s.blink.goal is not None, 10, "off")
    v.until(lambda: s.blink.goal is None, 20, "there")
    check("there", math.dist(h.at, (was[0] + by[0], was[1] + by[2])) < 0.35, (was, by, h.at))
    vr.settings()["blink"] = False
    v.close()


def test_your_own_body():
    """Whoever's in the mirror is under your own eyes too: walking about, and in the chair at the desk."""
    v = Visit({"talk": TALK})
    h, s, p = v.hub, vr.stage(v.view), v.heads[-1]
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    b = s.body
    p.grip = p.aim = [vr.Pose((-0.2, -0.4, -0.35)), vr.Pose((0.2, -0.4, -0.35))]
    p.head = vr.Pose((0.0, -0.05, -0.08), vr.turned(tilt=-60))
    v.until(lambda: b.shown, 30, "there you are")
    check("as in the mirror", b._look[:3] == (h.me.now["people"], h.me.now["role"], h.me.now["looks"]), b._look)

    def foot(side):
        return (b.matrix @ (*b.who.joint(b.pose, "foot." + side), 1))[:3]
    check("on the floor", all(abs(foot(q)[1] + 1.65) < 0.15 for q in "lr"), (foot("l"), foot("r")))
    v.shot("hub_body")
    fast = []
    p.stick[0] = (0.0, 0.8)
    v.until(lambda: fast.append(b.pace) or len(fast) > 25, 20, "a walk")
    check("the legs go too", max(fast) > 0.8, max(fast))
    v.shot("hub_body_walks")
    p.stick[0] = (0.0, 0.0)
    h.sit()
    p.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(tilt=-50))
    v.until(lambda: h.shut == 0, 10)
    v.until(lambda: b.shown and s.world.sits, 10, "sat down")
    knee, hip = ((b.matrix @ (*b.who.joint(b.pose, n), 1))[1] for n in ("shin.l", "hips"))
    check("knees up", abs(knee - hip) < 0.2, (knee, hip))
    v.shot("hub_body_sits")
    v.close()


def _hands(v):
    """put(side, place, way): a hand at a place in the house's axes, or in those of the room behind the mist."""
    def facing(way):
        z = -np.asarray(way, float) / np.linalg.norm(way)
        x = np.cross((0.0, 1.0, 0.0), z)
        x /= np.linalg.norm(x)
        return np.stack([x, np.cross(z, x), z], 1)

    def put(side, at, way=(0.0, 0.0, -1.0)):
        h, p = v.hub, v.heads[-1]
        W = np.array(vr.stage(v.view).world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        back = np.linalg.inv(W)
        p.grip[side] = p.aim[side] = vr.Pose((back @ (*at, 1.0))[:3], back[:3, :3] @ facing(way))
    return put


def test_the_workshop():
    """With hands: a stroke of clay, one of cubes, undone and done again; held, made bigger, and kept."""
    v = Visit({"talk": TALK})
    h, it, b = v.hub, v.hub.shop, v.hub.shop.bench
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    p, put = v.heads[-1], _hands(v)
    m = h.house.shop.matrix
    at = m[:3, 3] + m[:3, 2] * 1.4
    h.at, h.yaw, h._was = (float(at[0]), float(at[2])), 0.0, None
    v.until(lambda: h.me.who is not None, 60, "somebody's in the mirror")
    v.shot("hub_workshop_door")
    p.stick = {0: (0.0, 1.0), 1: (0.0, 0.0)}
    v.until(lambda: h.crafting, 10, "through the other mist")
    p.stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
    h.at = (0.0, 0.55)
    v.until(lambda: h.shut == 0, 5)
    middle, n = np.array(bench.AT), [0]

    def draw(side, way):
        """A hand's tool along a way through places, with the trigger held."""
        n[0] = 0

        def step(f):
            i = n[0]
            q = way[min(max(0, i - 3), len(way) - 1)]
            put(side, np.asarray(q) + (0.0, -0.012, 0.125 + min(0.05, b.size)))
            p.trigger[side] = 1.0 if 3 <= i < len(way) + 4 else 0.0
            n[0] += 1
        v.until(lambda: n[0] > len(way) + 8, 20, step=step)
    put(0, (-0.5, 0.6, 0.6))
    ring = [middle + 0.10 * np.array((math.sin(a), math.cos(a), 0)) for a in np.linspace(0, 5.5, 26)]
    draw(1, ring)
    check("a stroke's one step", [s.name for s in b.part.steps] == ["stroke"], [s.name for s in b.part.steps])
    check("where the hand went", b.part.ray(b._in(_at(middle + (0.1, 0, 0.3)))[0], (0, 0, -1)) is not None)
    check("and not in its middle", b.part.ray(b._in(_at(middle + (0, 0, 0.3)))[0], (0, 0, -1)) is None)
    v.until(lambda: not b.part.dirty, 10, "it's all on the GPU")
    check("in a few pieces", 0 < len(b.things) < 30, len(b.things))
    b.pick("cubes")
    b.colour = "gold"
    draw(1, [middle + (0.02 * i - 0.1, 0, 0) for i in range(11)])
    check("cubes", b.part.steps[-1].name == "blocks" and len(b.part.cubes.chunks) > 0)
    v.shot("hub_workshop")
    n[0], many = 0, len(b.part.steps)
    b.undo()
    check("undone", len(b.part.steps) < many and not b.part.cubes.chunks)
    b.redo()
    check("and done again", len(b.part.steps) == many and b.part.cubes.chunks)
    # B undoes, and A cuts
    p.buttons[1] = {"second"}
    v.until(lambda: len(b.part.steps) < many, 5, "B undoes", lambda f: put(1, middle + (0, 0, 0.15)))
    p.buttons[1] = {"first"}
    v.until(lambda: b.how == "cut", 5, "A goes on to cutting", lambda f: put(1, middle + (0, 0, 0.15)))
    p.buttons[1] = set()
    b.how = "add"
    # one hand takes it along, two make it bigger
    was = b.hold.copy()
    n[0] = 0

    def carry(f):
        k = min(1.0, max(0, n[0] - 6) / 10)
        for i, x in ((0, -0.12), (1, 0.12)):
            p.squeeze[i] = 1.0 if n[0] > 3 and n[0] < 24 else 0.0
            put(i, middle + (x * (1 + k), 0.05 * k, 0.05))
        n[0] += 1
    v.until(lambda: n[0] > 28, 10, step=carry)
    k = b.scale / np.linalg.norm(was[:3, 0])
    check("two hands make it bigger", 1.8 < k < 2.2, k)
    panel = h.tools
    v.until(lambda: panel in vr.stage(v.view).more, 5)
    W = np.array(vr.stage(v.view).world.origin, float)
    W[:3, 3] += (h.at[0], h.high, h.at[1])
    check("the tools are within reach", math.dist((W @ panel.at)[:3, 3], h.head()) < 1.1)
    # a pistol of it, for the bag; and it's a program
    b.piece.use, name = "weapon", b.piece.name
    bag = carried.bag()
    b.to_bag("pistol")
    mine = [q for q in bag.weapons if q["look"]["maker"] == "craft"]
    check("it's in the bag", len(mine) == 1 and mine[0]["look"]["name"] == name, bag.things)
    text = open(it.shelf.path(name)).read()
    check("and a program", "def build" in text and "stroke" in text, text[:300])
    b.new("part")
    v.until(lambda: it.shown.get(name, (0, None))[1] is not None, 30, "it's on a stand")
    v.shot("hub_workshop_stands")
    at = it._stands()[0]
    h.at = tuple(float(q) for q in at[[0, 2]] * 0.75)
    n[0] = 0
    v.until(lambda: n[0] > 3, 5, step=lambda f: (put(1, at + (0, 0.98, 0.1)), n.__setitem__(0, n[0] + 1)))
    p.squeeze[1] = 1.0
    v.until(lambda: b.piece.name == name, 5, "a grip opens it", lambda f: put(1, at + (0, 0.98, 0.1)))
    p.squeeze[1] = 0.0
    check("just as it was", [s.name for s in b.part.steps][:1] == ["stroke"])
    h.at, h._was = (0.0, 3.0), None
    h.yaw, p.stick = 0.0, {0: (0.0, 1.0), 1: (0.0, 0.0)}
    v.until(lambda: not h.crafting, 10, "and out again")
    p.stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
    v.until(lambda: h.shut == 0, 10)
    check("in the dressing room", h.dressing, h.at)
    check("it's on your hip", any(r[0] is h._made(name) for r in h._worn()))
    v.shot("hub_workshop_out")
    bag.things = [q for q in bag.things if q not in mine]
    bag.keep()
    v.close()


def _at(p):
    m = np.eye(4)
    m[:3, 3] = p
    return m


def test_the_workshop_on_a_screen():
    """With a mouse: what's drawn is under it; and a hat, that whoever's in the mirror wears."""
    v = Visit({"talk": TALK}, vr_=False)
    h, it, b, k = v.hub, v.hub.shop, v.hub.shop.bench, v.hub.keys
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    h._craft()
    v.until(lambda: h.me.who is not None, 40, "whom clothes are for")
    h.at = (0.0, 1.2)
    v.until(lambda: h.shut == 0, 5)
    it.sit(h.at)
    size, n, way = [0, 0], [0], []

    def step(f):
        size[:] = f.width, f.height
        i = n[0]
        if way:
            k.pointer = way[min(i, len(way) - 1)]
            if i == 2:
                k.clicked.add(1)
            k.buttons = {1} if 2 <= i < len(way) else set()
        n[0] += 1
    v.until(lambda: n[0] > 3, 5, step=step)
    w, high = size
    b.pick("ball")
    b.resize(0.06 / b.size)
    way += [(w * 0.42, high * 0.5)] * 5
    n[0] = 0
    v.until(lambda: n[0] > 9, 5, step=step)
    check("a ball", [s.name for s in b.part.steps] == ["ball"], b.said)
    b.pick("clay")
    b.colour = "red"
    b.resize(0.012 / b.size)
    way[:] = [(w * (0.36 + 0.01 * i), high * 0.5) for i in range(14)]
    n[0] = 0
    v.until(lambda: n[0] > 18, 5, step=step)
    s = b.part.steps[-1]
    pts = np.array(s.get("points")).reshape(-1, 3) if s.name == "stroke" else np.zeros((0, 3))
    check("a stroke along its front", len(pts) > 2 and pts[:, 2].max() > 0.02, (s, b.said))
    n[0] = 0
    way.clear()
    v.until(lambda: n[0] > 6 and not b.part.dirty, 10, step=step)
    for page in ("Tools", "Colours", "Parts", "Models", "Piece"):
        b._page = page
        n[0] = 0
        v.until(lambda: n[0] > 5, 5, step=step)
        v.flat("hub_workshop_" + page.lower())
    # clay into cubes, and a part of a kit
    b.whole(b.part, b.part.to_blocks)
    check("into cubes", b.part.cubes.chunks and not b.part.clay.chunks)
    b.undo()
    check("and back", b.part.clay.chunks and not b.part.cubes.chunks)
    # a hat
    b.new("outfit")
    b.part.name = "head"
    head = np.array(h.me.who.joints[people.AT["head"]])
    red = b.piece.number("red")
    b.do([clay.step("can", red, at=head + (0, 0.24, 0), size=(0.12, 0.12, 0.16)),
          clay.step("can", red, at=head + (0, 0.17, 0), size=(0.20, 0.20, 0.02))])
    n[0] = 0
    v.until(lambda: n[0] > 6 and not b.part.dirty, 10, step=step)
    v.flat("hub_workshop_hat")
    b.wear()
    h._stand_back()
    h._home()
    h.at, h.yaw, h.pitch = (-9.4, 0.0), -90.0, 0.0
    v.until(lambda: "outfit" in h.me.worn, 60, "it's cut for them")
    v.until(lambda: h.shut == 0 and len(h.me.rows()) == 4, 10, "and they wear it")
    v.flat("hub_workshop_worn")
    b.wear(False)
    v.until(lambda: not h.me.worn, 20, "and it's off again")
    v.close()


def test_the_armoury():
    v = Visit({"talk": TALK})
    h, g = v.hub, v.hub.store
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    p = v.heads[-1]
    h.at, h.yaw, p.stick = (0.0, -4.0), 180.0, {0: (0.0, 1.0), 1: (0.0, 0.0)}
    v.until(lambda: h.armed, 10, "through the mist")
    p.stick = {0: (0.0, 0.0), 1: (0.0, 0.0)}
    v.until(lambda: g.up(0) > 0.6, 10, "the racks come up")
    v.shot("hub_armoury_rising")
    v.until(lambda: all(g.up(i) >= 1.0 for i in range(6)) and h.shut == 0, 10, "all of them")

    def put(side, at, way=None):
        """A hand at a place there, that points some way."""
        W = np.array(vr.stage(v.view).world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        back = np.linalg.inv(W)
        pose = vr.Pose((back @ (*at, 1.0))[:3], None if way is None else back[:3, :3] @ facing(way))
        p.grip[side] = p.aim[side] = pose

    def facing(way):
        z = -np.asarray(way, float) / np.linalg.norm(way)
        x = np.cross((0.0, 1.0, 0.0), z)
        x /= np.linalg.norm(x)
        return np.stack([x, np.cross(z, x), z], 1)
    # a pistol, off its rack
    slot = next(s for s in g.slots if s.kind == "pistol" and s.rack == 2)
    m = g.lies(slot)
    h.at = tuple(float(q) for q in m[[0, 2], 3] * 0.6)
    n = [0]
    v.until(lambda: n[0] > 4, 5, step=lambda f: (put(1, m[:3, 3]), n.__setitem__(0, n[0] + 1)))
    v.shot("hub_armoury_rack")
    p.squeeze[1] = 1.0
    v.until(lambda: g.held(1) is not None, 5, "a pistol's taken", lambda f: put(1, m[:3, 3]))
    check("and it's gone from there", slot.full < 1.0)
    faces = lambda: np.array(vr.stage(v.view).world.origin)[:3, 2]
    was, turned = h.at, faces()
    p.stick[0], p.stick[1] = (0.0, -1.0), (1.0, 0.0)     # (what's held is no hindrance to walking and turning)
    v.until(lambda: math.dist(h.at, was) > 0.3 and math.dist(faces(), turned) > 0.2, 5, "you walk and turn with it")
    p.stick[0] = p.stick[1] = (0.0, 0.0)
    check("and still hold it", g.held(1) is not None)
    # each plate in turn, as far as they go
    h.at, count = (0.0, 0.0), [0]
    hand = np.array((0.15, 1.40, -0.35))

    def shoot(f):
        up = [q for q in g.plates if not q.down]
        if not up or g.held(1) is None:
            return
        q = min(up, key=lambda q: -q.z)
        far = math.dist(hand[[0, 2]], q.at(g.time)) / 55.0
        x, z = q.at(g.time + far)
        put(1, hand, np.array((x, 1.45, z)) - hand - (0, 0.038, 0))
        count[0] += 1
        p.trigger[1] = 1.0 if count[0] % 12 < 4 else 0.0
    v.until(lambda: sum(q.down for q in g.plates) >= 2, 20, "two plates are down", shoot)
    v.until(lambda: len(g.bolts) > 0, 5, "a shot", shoot)
    v.shot("hub_armoury_range")
    v.until(lambda: g.took is not None, 45, "all of them", shoot)
    check("the time's kept", g.best is not None and g.words()[0].startswith("All down"), g.words())
    p.trigger[1] = 0.0
    # many in the air at once, and it isn't the oldest that ends first
    way, was = np.array((0.0, 0.0, -1.0)), g.bolts
    g.bolts = [[np.array((0.02 * i, 30.0, 0.0)), way, 55.0, 0, left] for i, left in enumerate((9.0, 0.1, 9.0, 0.1))]
    g._fly(0.01)
    check("a burst of shots", [q[4] > 8 for q in g.bolts] == [True, True], g.bolts)
    g.bolts = was
    v.until(lambda: not any(q.down for q in g.plates), 10, "and they're up again")
    # let go of, it falls; a grenade thrown among the plates fells some
    p.squeeze[1] = 0.0
    v.until(lambda: g.held(1) is None, 5, "it's let go of")
    loose = g.tools[0]
    v.until(lambda: loose.matrix[1, 3] < 0.2, 5, "and falls")
    slot = next(s for s in g.slots if s.kind == "grenade" and s.rack == 3)
    m = g.lies(slot)
    h.at = tuple(float(q) for q in m[[0, 2], 3] * 0.6)
    v.until(lambda: g.near(m[:3, 3]) is slot, 5, step=lambda f: put(1, m[:3, 3]))
    p.squeeze[1] = 1.0
    v.until(lambda: g.held(1) is not None, 5, "a grenade", lambda f: put(1, m[:3, 3]))
    h.at, t, n[0] = (0.0, -1.0), [0.0], 0

    def throw(f):
        n[0] += 1
        if n[0] > 8:                                     # (drawn back first: where the hand was matters)
            t[0] += min(f.dt, 0.05)
        put(1, (0.0, 1.5 + 2.5 * t[0], -1.0 - 8.0 * t[0]), (0, 0, -1))
        if t[0] > 0.18:
            p.squeeze[1] = 0.0
    v.until(lambda: g.held(1) is None, 5, "thrown", throw)
    check("it's lit", g.tools[-1].fuse is not None)
    v.until(lambda: any(q.down for q in g.plates), 8, "and fells some")
    # a pistol from across the room, for who likes it
    slot = next(s for s in g.slots if s.kind == "pistol" and s.rack == 2 and s.full >= 1.0)
    m, n[0] = g.lies(slot), 0
    stood = m[:3, 3] * 0.45 + (0.0, 1.3 - m[1, 3] * 0.45, 0.0)
    h.at = float(stood[0]), float(stood[2])

    def point(f):
        n[0] += 1
        put(1, stood, m[:3, 3] - stood)
    v.until(lambda: n[0] > 5, 5, step=point)
    check("nothing's taken from afar by itself", g.near(stood) is None and vr.stage(v.view).afar._was[1] is None)
    vr.keep(afar={"hub": True})
    v.until(lambda: vr.stage(v.view).afar._was[1] is not None, 5, "it's pointed at", point)
    v.shot("hub_armoury_afar")
    p.squeeze[1] = 1.0
    v.until(lambda: g.held(1) is not None, 5, "and taken from there", point)
    tool = g.held(1)
    check("it flies", 0.2 < math.dist(tool.matrix[:3, 3], stood) < 5.0, tool.matrix[:3, 3])
    v.until(lambda: not tool.lead.any(), 3, "it's there", point)
    check("in the hand", math.dist(tool.matrix[:3, 3], stood) < 0.1, tool.matrix[:3, 3])
    p.squeeze[1] = 0.0
    v.until(lambda: g.held(1) is None, 5, "and let go of")
    vr.keep(afar={})
    h.at, h.yaw, p.stick = (0.0, 2.5), 0.0, {0: (0.0, 1.0), 1: (0.0, 0.0)}
    v.until(lambda: not h.armed, 10, "back in the hall")
    v.close()


BAG = '''"""Bag: what's come along, for the hub's tests."""
import time
from andopy_gui import carried
b = carried.bag()
print(carried.active(), [(q["name"], q["shots"]) for q in b.weapons], b.out and b.out["name"])
b.weapons[0]["shots"] = 7
carried.give(carried.charm("pace", whence="Bag"))
'''


def test_the_bag():
    """A rifle over the shoulder and a pistol in the hand go out of the armoury, into a world, and back with what's left
    in them; and the armoury fills them again."""
    v = Visit({"bag": BAG})
    h, g, bag = v.hub, v.hub.store, carried.bag()
    bag.things, bag.out = [], None
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    p = v.heads[-1]
    h.at, h.yaw = (0.0, -4.9), 180.0
    h._in()
    v.until(lambda: all(g.up(i) >= 1.0 for i in range(6)) and h.shut == 0, 10, "the racks are up")

    def put(side, at):
        W = np.array(vr.stage(v.view).world.origin, float)
        W[:3, 3] += (h.at[0], h.high, h.at[1])
        p.grip[side] = p.aim[side] = vr.Pose((np.linalg.inv(W) @ (*at, 1.0))[:3])

    def take(kind, rack):
        slot = next(s for s in g.slots if s.kind == kind and s.rack == rack)
        at = g.lies(slot)[:3, 3]
        h.at, n = tuple(float(q) for q in at[[0, 2]] * 0.6), [0]
        v.until(lambda: n[0] > 4, 5, step=lambda f: (put(1, at), n.__setitem__(0, n[0] + 1)))
        p.squeeze[1] = 1.0
        v.until(lambda: g.held(1) is not None, 5, f"a {kind}'s taken", lambda f: put(1, at))
    take("rifle", 2)
    h.at, n = (0.0, 0.0), [0]

    def back(f):
        n[0] += 1
        put(1, g.places["shoulder_right"][:3, 3])
        if n[0] > 12:                                    # (the hand's still by then)
            p.squeeze[1] = 0.0
    v.until(lambda: g.held(1) is None, 5, "it's let go of over the shoulder", back)
    check("and stays there", g.tools[0].place == "shoulder_right", vars(g.tools[0]))
    take("pistol", 2)
    h._out()
    check("both are in the bag, full", [(q["name"], q["shots"]) for q in bag.weapons]
          == [("Grown rifle", 90), ("Grown pistol", 40)] and bag.out is bag.weapons[1], bag.things)
    p.squeeze[1] = 0.0
    p.grip[1] = p.aim[1] = vr.Pose((0.3, -0.3, -0.4))
    v.until(lambda: len(h._worn()) == 2, 5, "they're worn in the hall")
    p.head = vr.Pose((0.0, 0.0, 0.0), vr.turned(tilt=-75.0))
    v.until(lambda: h.shut == 0, 5, "the way's open")
    v.shot("hub_worn")
    p.head, carried.showing, n = vr.Pose(), True, [0]
    v.until(lambda: n[0] > 6, 5, step=lambda f: n.__setitem__(0, n[0] + 1))
    v.shot("hub_bag")
    carried.showing = False
    said = []

    def see(f):
        if h.run is not None and h.run.said:
            said.append(h.run.said)
    h.go(h.shelf.worlds[0], h.house.arches[0])
    v.until(lambda: said and "Grown" in said[-1], 30, "in the world", see)
    check("they came along", "True [('Grown rifle', 90), ('Grown pistol', 40)] Grown pistol" in said[-1], said[-1:])
    v.until(lambda: h.run is None, 20, "it's over", lambda f: h.run is not None and h.run.over and h._arrive())
    check("back with what's left", bag.weapons[0]["shots"] == 7 and len(bag.charms) == 1, bag.things)
    h.report = None
    h._in()
    check("they're in their places there", {t.place for t in g.tools} == {"shoulder_right", "hip_right"},
          [vars(t) for t in g.tools])
    h._out()
    check("and are filled", [q["shots"] for q in bag.weapons] == [90, 40] and len(bag.charms) == 1, bag.things)
    bag.things, bag.out = [], None
    bag.keep()
    v.close()


def test_the_bag_on_a_screen():
    v = Visit({"talk": TALK}, vr_=False)
    h, g, bag = v.hub, v.hub.store, carried.bag()
    bag.things, bag.out = [], None
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    h.at, h.yaw = (0.0, -4.9), 180.0
    h._in()
    v.until(lambda: all(g.up(i) >= 1.0 for i in range(6)) and h.shut == 0, 10, "the racks are up")
    eye, ahead = (0.0, 1.6, 0.0), (0.0, 0.0, -1.0)
    for kind in ("rifle", "rifle", "rifle", "knife"):
        g.sight = next(s for s in g.slots if s.kind == kind and s.full >= 1.0)
        slot, near = g.sight, g.lies(g.sight)[:3, 3]
        at = near * (0.6, 1.0, 0.6)
        g.look(0.01, at, near - at, False, False, True, False)
        check(f"a {kind}'s in the hand", g.held(1) is not None and g.held(1).kind == kind and slot.full < 1.0)
    check("two are worn, and the third's let go of", sorted(t.place or "" for t in g.tools)
          == ["", "", "shoulder_left", "shoulder_right"], [vars(t) for t in g.tools])
    g.swap()
    check("another in the hand", g.held(1).kind == "rifle", vars(g.held(1)))
    g.look(0.01, eye, ahead, False, False, False, True)
    check("dropped", g.held(1) is None)
    h._out()
    check("what's left goes along", [q["name"].split()[-1] for q in bag.weapons] == ["rifle", "knife"], bag.things)
    v.until(lambda: h.shut == 0, 5, "back in the hall")
    carried.showing = True
    v.flat("hub_flat_bag")
    carried.showing, bag.things = False, []
    bag.keep()
    v.close()


def test_the_fun_hall():
    """Through its door, up a ladder, down a slide, a ball picked up and thrown, and the bouncy castle."""
    v = Visit({"cube": CUBE % 60})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    it, head, s = h.fun, v.heads[-1], vr.stage(v.view)
    h.at, h._was, h.yaw = (11.3, -8.4), None, 90.0
    v.until(lambda: h.yaw == 90.0, 1, "facing it")

    def to(*ways, tol=0.25):
        """Walks by the stick, to one place after another: (x, z), or with a height to be at."""
        ways, seen = list(ways), []

        def step(f):
            seen.append(it.walker.duck if it.on else 0.0)
            head.stick[0] = (0.0, 0.0)
            if not ways:
                return
            x, z, *y = ways[0]
            d = np.array((x - h.at[0], z - h.at[1]))
            if np.linalg.norm(d) < tol and (not y or abs(it.p[1] - y[0]) < 0.2):
                ways.pop(0)
            if it.on and it.walker.riding is not None:
                return
            m = s.world.matrix if hasattr(s.world, "matrix") else np.array(s.world.origin)
            a = m[:3, :3] @ (s.head.R @ (0.0, 0.0, -1.0))
            a = a[[0, 2]] / max(1e-6, float(np.hypot(a[0], a[2])))
            d /= max(1e-6, np.linalg.norm(d))
            head.stick[0] = (float(-a[1] * d[0] + a[0] * d[1]), float(a @ d))
        v.until(lambda: not ways, 120, f"walked to {ways[-1]}", step)
        head.stick[0] = (0.0, 0.0)
        return max(seen)

    to((13.5, -8.4))
    check("in the fun hall", it.on and not h.gaming, h.at)
    v.shot("hub_fun_door")
    cell = it.hall.cell

    def at(i, j, k):
        x, y, z = cell(i, j, k)
        return x, z, y
    it.enter((cell(2, 2, 0)[0], 0.0, cell(2, 2, 0)[2]), v.view)
    h.at = float(it.p[0]), float(it.p[2])
    duck = to(at(2, 3, 0), at(2, 4, 1))
    check("up a ladder, bent down", it.p[1] > 1.2 and duck > 0.3, (it.p, duck))
    v.shot("hub_fun_net")
    x, y, z = cell(4, 0, 3)
    it.enter((x, y, z), v.view)
    h.at, went = (x, z), []
    v.until(lambda: it.wading, 90, "down the slide, into the balls",
            lambda f: (went.append(it.walker.riding is not None), to_slide(head, s, went)))
    head.stick[0] = (0.0, 0.0)
    check("it was the slide", any(went))
    v.until(lambda: it.walker.on, 5, "on its floor")
    v.shot("hub_fun_balls")
    n = int(np.argmin(np.linalg.norm(it.where - (it.p + (0.3, 0.5, 0.3)), axis=1)))
    ball, W, count = it.balls[n], [], [0]

    def grab(f):
        count[0] += 1
        W[:] = [np.array(s.world.origin)]
        W[0][:3, 3] += (h.at[0], h.high, h.at[1])
        p = np.linalg.inv(W[0]) @ (*it.where[n], 1.0)
        if count[0] < 40:
            head.grip[1] = head.aim[1] = vr.Pose(p[:3])
            head.squeeze[1] = 1.0 if count[0] > 15 else 0.0
    v.until(lambda: count[0] > 45, 60, "it's taken", grab)
    held = [q.held for q in it.world.hands.sides]
    check("a ball in the hand", ball in held or any(b in held for b in it.balls), held)
    stood, turned = h.at, s.world.origin[:3, 2].copy()
    head.stick[0], head.stick[1] = (0.0, 1.0), (1.0, 0.0)
    v.until(lambda: math.dist(h.at, stood) > 0.1 and math.dist(s.world.origin[:3, 2], turned) > 0.2, 5,
            "you wade and turn with it")
    head.stick[0] = head.stick[1] = (0.0, 0.0)
    check("and still hold it", any(q.held in it.balls for q in it.world.hands.sides if q.held is not None))
    was = head.grip[1].p.copy()

    def throw(f):
        count[0] += 1
        k = min(1.0, (count[0] - 46) / 14)
        head.grip[1] = head.aim[1] = vr.Pose(was + (0.0, 0.7 * k, -0.5 * k))
        head.squeeze[1] = 0.0 if k > 0.8 else 1.0
    got = next(b for b in it.balls if b in held)
    here = it.world.matrices([got])[0, :3, 3]
    v.until(lambda: count[0] > 66, 60, "and let go of", throw)
    check("not held", got not in [q.held for q in it.world.hands.sides])
    v.until(lambda: np.linalg.norm(it.world.matrices([got])[0, :3, 3] - here) > 0.5, 5, "thrown")
    it.enter((24.6, 0.45, -10.8), v.view)
    h.at, high = (24.6, -10.8), []
    head.buttons[1] = {"first"}
    v.until(lambda: len(high) > 90, 90, "bounced a while", lambda f: high.append(it.p[1]))
    head.buttons[1] = set()
    check("bouncing", max(high) > 1.3, max(high))
    v.shot("hub_fun_castle")
    v.until(lambda: it.walker.on and it.p[1] < 0.6, 90, "and still again")
    it.enter((13.0, 0.0, -8.4), v.view)
    h.at = 13.0, -8.4
    to((10.6, -8.2))
    check("out again", not it.on and it.world.hands is None and h.high < 1.7, h.high)
    check("nothing's wrong", h.report is None, h.report)
    v.close()


class _Midway:
    """A visit to the fun hall's games."""

    def __init__(self):
        self.v = v = Visit({"cube": CUBE % 60})
        self.h, self.head, self.s = v.hub, v.heads[-1], vr.stage(v.view)
        v.until(lambda: self.h.mode == "house" and self.h.shut == 0, what="the house is up")
        self.it, self.way = self.h.fun, self.h.fun.games

    def at(self, name, back=0.30):
        """Goes and stands at one."""
        q = next(g for g in self.way.games if g.NAME == name)
        p, d = q.w((0, 0, back)), q.way((0, 0, -1))
        if not self.it.on:
            self.h.at = float(p[0]), float(p[2])
            self.v.until(lambda: self.it.on, 5, "in the hall")
        self.it.enter(p, self.v.view)
        self.h.at, self.h.yaw = (float(p[0]), float(p[2])), math.degrees(math.atan2(d[0], d[2]))
        self.v.until(lambda: self.way.near is q, 5, f"at {name}")
        return q

    def hand(self, p, grip=0.0, tip=False):
        """The right hand to a place in the world: or the end of its finger."""
        W = np.array(self.s.world.origin)
        W[:3, 3] += (self.h.at[0], self.h.high, self.h.at[1])
        p = (np.linalg.inv(W) @ (*p, 1.0))[:3]
        if tip:
            hand = self.it.world.hands.sides[1].hand
            p = p + hand.grip.p - hand.tip if hand.here else p
        self.head.grip[1] = self.head.aim[1] = vr.Pose(p)
        self.head.squeeze[1] = grip

    def look(self, p):
        """The head turned to a place in the world."""
        W = np.array(self.s.world.origin)
        W[:3, 3] += (self.h.at[0], self.h.high, self.h.at[1])
        at = self.head.head.p
        z = at - (np.linalg.inv(W) @ (*p, 1.0))[:3]
        z = z / np.linalg.norm(z)
        x = np.cross((0, 1, 0), z)
        x = x / np.linalg.norm(x)
        self.head.head = vr.Pose(at, np.stack([x, np.cross(z, x), z], 1))
        self.wait(0.15)

    def moves(self, *stops, tip=False):
        """The hand along (seconds, place, grip); the places are the game's own. tip: the end of its finger."""
        n, t0 = [0], [0.0]

        def step(f):
            t = t0[0] = t0[0] + min(0.05, f.dt)               # (as the hub counts them)
            for (a, p, _), (b, q, g) in zip(stops, stops[1:]):
                if t < b:
                    k = max(0.0, (t - a) / (b - a))
                    return self.hand(np.asarray(p) * (1 - k) + np.asarray(q) * k, g, tip)
            n[0] = 1
        self.v.until(lambda: n[0], stops[-1][0] * 4 + 15, "moved", step)

    def hold(self, seconds):
        """A, held down so long, and let go of."""
        self.head.buttons[1] = {"first"}
        self.wait(seconds)
        self.head.buttons[1] = set()
        self.wait(0.0)                                   # (a frame of it: or the next is the same press)

    def wait(self, seconds):
        """Till so much of the hall's own time has gone by."""
        t = self.it.time
        self.v.until(lambda: self.it.time - t > seconds, seconds * 8 + 10)


def test_the_midway_by_hand():
    """A dart thrown, a lever bent, a wheel pulled round and a button pushed, all with the hand itself."""
    m = _Midway()
    v, it, purse = m.v, m.it, m.way.purse
    q = m.at("NIGHT DARTS")
    v.until(lambda: it.world.hands is not None and it.world.hands.sides[1].hand.here, 5, "a hand")
    dart = q.w(q.homes[2])
    m.moves((0, dart + (0, 0.1, 0), 0), (0.5, dart, 0.0), (0.9, dart, 1.0))
    check("a dart in the hand", it.world.hands.sides[1].held is q.darts.all[2])
    v.shot("hub_midway_dart")
    back, on = q.w((0.1, 1.55, 0.10)), q.w((0.1, 1.66, -0.55))
    m.moves((0, dart, 1), (0.4, back, 1.0), (0.6, back, 1.0), (0.74, on, 1.0), (0.80, on + (on - back) * 0.4, 0.0))
    v.until(lambda: q.state[2] in ("stuck", "missed"), 5, "it's flown")
    check("thrown at the board", q.state[2] in ("stuck", "missed"), (q.state, q.said))
    q = m.at("FROG FLIGHT")
    up = q.where()
    m.moves((0, up, 0), (0.4, up, 0.0), (0.7, up, 1.0), (1.2, up - (0, 0.18, 0), 1.0), (1.4, up - (0, 0.18, 0), 1.0))
    check("the lever's bent", q.pull > 0.25, q.pull)
    v.shot("hub_midway_frog")
    m.moves((0, up - (0, 0.18, 0), 0), (0.1, up, 0.0))
    v.until(lambda: "waits" not in q.state[:1] and q.state[0] != "flies", 8, "the frog's come down")
    q = m.at("THE BIG WHEEL", 0.40)
    a, had = [q.w(q.AT + (q.R * math.cos(t), q.R * math.sin(t), 0.03)) for t in (0.3, 0.0, -0.3, -0.6)], purse.tickets
    m.moves((0, a[0], 0), (0.4, a[0], 0.0), (0.7, a[0], 1.0), (0.78, a[1], 1.0), (0.86, a[2], 1.0), (0.94, a[3], 1.0),
            (1.0, a[3], 0.0))
    v.until(lambda: q.state == "spins", 5, "round it goes")
    v.shot("hub_midway_wheel")
    v.until(lambda: q.over is not None, 40, "it's stopped")
    check("it paid", purse.tickets == had + q.PAYS[q._part()], (purse.tickets, q.said))
    q = m.at("TIDE OF COINS")
    n, t = len(q.coins), it.time
    b = q.M @ np.append(q.BUTTON, 1.0)

    def push(f):
        k = min(1.0, (it.time - t) / 1.0)
        m.hand(b[:3] + (0, 0.12 * (1 - k) - 0.01, 0), 0.0, True)
    v.until(lambda: len(q.coins) > n, 20, "a coin's fallen", push)
    v.shot("hub_midway_coins")
    check("nothing's wrong", m.h.report is None, m.h.report)
    v.close()


def test_the_midway():
    """The same with A and the stick; and tickets are kept."""
    from andopy_gui.hub import midway
    m = _Midway()
    v, h, it, purse = m.v, m.h, m.it, m.way.purse
    q = m.at("MOON ROLLER")
    high = it.p[1]
    m.hold(0.4)
    check("A doesn't jump there", it.p[1] < high + 0.05, it.p)
    v.until(lambda: q.gone, 60, "a ball's in")
    v.shot("hub_midway_roller")
    q = m.at("RIM RUSH")
    m.hold(0.7)
    v.until(lambda: max(float(q.own(b.p)[1]) for b in q.balls) > 1.5, 8, "a ball's in the air")
    v.shot("hub_midway_hoops")
    q = m.at("DEEP SEA CLAW")
    m.hold(0.1)
    v.until(lambda: m.way.busy, 5, "the claw has the stick")
    was, here = q.at_.copy(), h.at
    m.head.stick[0] = (0.8, 0.0)
    m.wait(0.8)
    m.head.stick[0] = (0.0, 0.0)
    check("it steers, and you stand still", abs(q.at_[0] - was[0]) > 0.1 and math.dist(here, h.at) < 0.05,
          (q.at_, h.at))
    m.hold(0.1)
    v.shot("hub_midway_claw")
    v.until(lambda: not m.way.busy, 5, "down it goes")
    m.at("CATCH THE COMET")
    had = purse.tickets
    m.hold(0.1)
    v.until(lambda: purse.tickets > had, 5, "that always gives some")
    v.shot("hub_midway_comet")
    check("they're kept", midway.Purse().tickets == purse.tickets, purse.path)
    check("nothing's wrong", h.report is None, h.report)
    v.close()


def test_the_prize_counter():
    """A toy bought by hand and thrown in the crate, the nickel and the cube with A; and all of it's kept."""
    from andopy_gui import prizes
    from andopy_gui.hub import counter, midway
    m = _Midway()
    v, it, purse, q = m.v, m.it, m.way.purse, m.at("PRIZES", 0.75)
    v.until(lambda: it.world.hands is not None and it.world.hands.sides[1].hand.here, 5, "a hand")
    prizes.shelf().read()
    i = next(k for k, p in enumerate(counter.PRIZES) if p.name == "ROCKET")
    p, side, bell = counter.PRIZES[i], it.world.hands.sides[1], q.w(q.BELL + (0, 0.03, 0))
    purse.tickets = 100
    up, toy = np.array((0, 0.15, 0)), q.w(p.at)
    grab = (0, toy + up, 0), (0.4, toy, 0.0), (0.7, toy, 1.0), (1.1, toy + up, 1.0)
    m.moves(*grab)
    check("it's in the hand", side.held is q.here[i])
    v.shot("hub_counter_hand")

    def rings():
        m.moves((0, bell + up, 1.0), (0.5, bell + up, 1.0), (0.9, bell, 1.0), (1.2, bell + up, 1.0), tip=True)
    rings()
    check("not enough for it", q.rung > 0 and not q.yours and purse.tickets == 100, (q.said, q.rung))
    purse.tickets = p.cost + 7
    rings()
    check("bought", len(q.yours) == 1 and q.yours[0][1] is side.held and purse.tickets == 7,
          (q.said, purse.tickets, q.yours))
    check("another's in its place", np.linalg.norm(q.here[i].p - toy) < 0.05, q.here[i].p)
    crate = q.w(counter.CRATE + (0, 0.45, 0))
    m.moves((0, bell + up, 1.0), (1.2, crate, 1.0), (2.2, crate, 1.0), (2.3, crate, 0.0))
    m.wait(1.0)
    at = q.own(q.yours[0][1].p) - counter.CRATE
    check("in the crate", abs(at[0]) < 0.36 and abs(at[2]) < 0.35 and 0.0 < at[1] < 0.4, at)
    for name, what in (("1UP NICKEL", "nickels"), ("RAINBOW CUBE OF DOOM", "cube")):
        i = next(k for k, p in enumerate(counter.PRIZES) if p.name == name)
        purse.tickets = counter.PRIZES[i].cost + 5
        m.look(q.w(counter.PRIZES[i].at))
        m.hold(0.1)
        check(f"{name} is chosen", q.pick == i, (q.pick, q.said))
        v.shot(f"hub_counter_{what}")
        m.hold(0.1)
        check(f"{name} is won", getattr(prizes.shelf().read(), what) == (1 if what == "nickels" else prizes.CUBES)
              and purse.tickets == 5, (q.said, purse.tickets))
        m.wait(3.0)
    purse.tickets = 2000000
    m.hold(0.1)
    m.wait(0.2)
    m.hold(0.1)
    check("one whole cube's enough", purse.tickets == 2000000 and "WHOLE" in q.said, q.said)
    v.shot("hub_counter")
    check("they're kept", prizes.Shelf().toys.get("ROCKET") == 1 and midway.Purse().best is not None,
          prizes.Shelf().toys)
    check("nothing's wrong", m.h.report is None, m.h.report)
    v.close()


def test_the_fun_halls_ways():
    """Every way through it can be walked with a stick alone: stairs, cages, ladders, tubes and slides."""
    from andopy_gui.hub import fun, playhall
    f = fun.Fun(lambda *a: None)
    hall = playhall.Hall()
    f.make(hall)

    def cell(*c):
        x, y, z = hall.cell(*c)
        return x, z, y

    def go(name, start, ways, most=60.0, hold=False):
        f.enter(start, None)
        ways, n = list(ways), 0
        while ways and n < most * 60:
            x, z, *y = ways[0]
            d = np.array((x - f.p[0], 0.0, z - f.p[2]))
            far = np.linalg.norm(d)
            if far < 0.25 and (not y or abs(f.p[1] - y[0]) < 0.2):
                ways.pop(0)
                continue
            want = d / max(far, 1e-6) * min(2.1, far * 8) * (f.walker.riding is None)
            f.step(1 / 60, want / max(np.linalg.norm(want), 1e-6), want, False, hold)
            n += 1
        check(name, not ways, (f.p, ways[:1]))
    go("up both stairs, round the top", (20, 0, -12.0),
       [(21, -13.2), (23.4, -13.8), (23.4, -15.1), (16, -15.1, 3.6), (14.5, -7.1, 3.6), (24, -5.2, 3.6),
        (24, -7.1, 3.6), (16, -7.1, 7.2), (17, -18, 7.2), (26.5, -18, 7.2)])
    go("into the corner nobody tells you of", (17, 7.2, -16.0),
       [(17, -18.6, 7.2), (15.4, -19.4, 7.2), (13.65, -19.3, 7.2)])
    x, _, z = hall.cell(0, 2, 2)
    go("through the tower", (hall.cell(0, 0, 0)[0], 0, -11.6),
       [cell(0, 0, 0), cell(0, 1, 0), cell(2, 1, 0), cell(2, 2, 0), cell(2, 4, 1), cell(4, 4, 1), cell(4, 3, 1),
        cell(4, 1, 2), cell(4, 2, 2), cell(2, 2, 2), cell(0, 2, 2), (27.0, z, 2.6), (27.0, -13.2, 2.6), cell(0, 0, 2),
        cell(2, 0, 3), cell(3, 0, 3), cell(4, 0, 3), (hall.cell(4, 0, 3)[0], -11.5), (31.5, -10)], 90)
    check("among the balls", f.wading, f.p)
    go("out of them", tuple(f.p), [(29.55, -9.2), (28.7, -9.2), (28.0, -9.0, 0)])
    go("the tube from the balcony", (24, 3.6, -18.4),
       [(25.6, -18.37), cell(0, 4, 3), cell(2, 4, 3), cell(2, 3, 3), cell(4, 3, 3), cell(4, 1, 3)])
    x, y, z = hall.cell(5, 1, 1)
    go("the small slide", (x, y, z), [cell(5, 0, 1), (x, -8.0)])
    go("on to the castle", (21, 0, -10.8), [(22.5, -10.8), (24.8, -10.8)])
    f.close()


def to_slide(head, s, went):
    """The stick, for going the way its slide does (+z), till they're on it."""
    a = np.array(s.world.origin)[:3, :3] @ (s.head.R @ (0.0, 0.0, -1.0))
    a = a[[0, 2]] / max(1e-6, float(np.hypot(a[0], a[2])))
    head.stick[0] = (0.0, 0.0) if any(went) else (float(a[0]), float(a[1]))


def test_on_your_arm():
    """The hub's own wrist display: the time and your tickets, and a menu with the worlds, the bag and the way out."""
    from andopy_gui import wrist
    v = Visit({"bag": BAG})
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    n = [0]
    v.until(lambda: n[0] > 4, 5, step=lambda f: n.__setitem__(0, n[0] + 1))
    w = wrist.of(v.view)
    check("arm: the time and tickets", len(w.lines) >= 2 and ":" in w.lines[0] and "tickets" in w.lines[1], w.lines)
    check("arm: its menu's sound", w.menu is not None and not w.menu.missing(), w.menu and w.menu.missing())
    rows = w.menu.fills["worlds"]()
    check("arm: with every world", [t for t, _ in rows] == [x.title for x in h.shelf.worlds] and rows, rows)
    w.toggle(True)
    n[0] = 0
    v.until(lambda: n[0] > 4 and w.open, 5, "arm: it's up", lambda f: n.__setitem__(0, n[0] + 1))
    v.shot("hub_arm")
    w.menu.does["bag"]()
    n[0] = 0
    v.until(lambda: n[0] > 2, 5, step=lambda f: n.__setitem__(0, n[0] + 1))
    check("arm: the bag from there", carried.showing and not w.open, (carried.showing, w.open))
    carried.showing = False
    rows[0][1]()
    v.until(lambda: h.mode != "house", 20, "arm: and off to a world")
    v.close()


def test_on_a_screen():
    v = Visit({"cube": CUBE % 3000}, vr_=False)
    h = v.hub
    v.until(lambda: h.mode == "house" and h.shut == 0, what="the house is up")
    h.go(h.shelf.worlds[0], h.house.arches[0])
    v.until(lambda: h.mode == "away", 20, "the world has a window of its own")
    v.until(lambda: h.mode == "house", 40, "and back")
    check("nothing's wrong", h.report is None, h.report)
    h.sit()
    v.until(lambda: h.shut < 0.6, 5, "at the computer")
    v.flat("hub_flat")
    h.desk.app.wants = "leave"
    v.until(lambda: not h.seated, 5, "and up again")
    h.at, h.yaw, h.choosing = (-9.2, 0.0), 270.0, True
    v.until(lambda: h.me.pose is not None, 30, "in the mirror")
    v.flat("hub_flat_mirror")
    h.choosing, h.at, h.yaw = False, (0.0, -4.95), 180.0
    h._in()
    g = h.store
    v.until(lambda: g.up(2) >= 1.0 and h.shut == 0, 10, "the armoury")
    to = g.lies(next(s for s in g.slots if s.kind == "rifle" and s.rack == 3))[:3, 3]
    h.at = float(to[0] * 0.6), float(to[2] * 0.6)
    to = to - (h.at[0], h.high, h.at[1])
    h.yaw, h.pitch = math.degrees(math.atan2(to[0], to[2])), math.degrees(math.asin(to[1] / np.linalg.norm(to)))
    v.until(lambda: g.sight is not None and g.sight.kind == "rifle", 5, "a rifle's looked at")
    g.take(g.sight, 1, np.eye(4))
    h.at, h.yaw, h.pitch = (0.0, 1.0), 180.0, 0.0
    v.flat("hub_flat_armoury")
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
            from andopy_gui import net
            if net.current() is not None:                # (or those after it would be in its room)
                net.current().close()
        print(f"-- {name}  {time.perf_counter() - t:.0f}s", flush=True)
    shutil.rmtree(KEPT, ignore_errors=True)
    print("FAILED: " + ", ".join(failures) if failures else "all hub tests passed")
    sys.exit(bool(failures))
