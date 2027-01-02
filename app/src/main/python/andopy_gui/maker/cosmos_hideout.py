"""Your bases on the asteroids of a space game, as you build them and live in them (the rules: procibattle.hideout).

    game.hide.step(dt)                                   # each frame, before the walk
    game.hide.rows(v)                                    # for the picture: what stands there, and its lamps
    game.hide.build()                                    # B, outside in your suit by a rock: begins to, or is done

A base is a homes.site.Site, drawn with its rock. Near to it, your axes are its own (cosmos_walk.Walk.level): down is
down for both, there's a pull in its rooms, and what's loose in it lies where it's put. The tools are the home's."""
import math
from types import SimpleNamespace

import numpy as np

from andopy_gui import imgui, vr
from andopy_gui.homes import builder, ghosts, panel, site, tools
from andopy_gui.leaves import Leaves
from andopy_gui.maker.cosmos_art import matrix
from andopy_gui.maker.cosmos_sea import Flood
from procibattle import anchorage, deepspace as ds, hideout, joinery, seaholds
from procibattle.skirmish import Rock
from procibattle.universe import GOODS

SEEN = 1500.0                                            # metres: how near a rock is when its base is drawn
NEAR, AWAY = 6.0, 10.0                                   # from all of it: when you're there; when you aren't any more
FAR = 120.0                                              # metres: how far off a dock may be put
POINTS, WALKS = 14.0, 40.0                               # how far off a place for one may be; and one you go on with
RISE = 7.0                                               # metres over the sea that jets lift you out of it
OPEN = 0.03                                              # of a hatch: it lets the air by, then
LAND = (-12, -12, 12, 12)                                # what's marked of the ground


class _Busy:
    """What the tools ask of an imgui.Renderer."""

    @staticmethod
    def busy():
        return imgui.is_popup_open("", imgui.PopupFlags_.any_popup) or imgui.is_any_item_active()


class Hideout(tools.Tools):
    """One for a Voyage. rock, base: the nearest there is; near: whether you're by it; building: whether you are."""

    def __init__(self, game):
        self.game, self.ui = game, _Busy
        self.rock = self.base = self.site = self.leaves = None
        self.near = self.building = self.weighs = False
        self.builder = builder.Builder(hideout.plot(), self._sounds)
        self.panel = panel.Panel(self.builder, ("Base", self._page))
        self.panel.ship = True
        self.ghosts = ghosts.Ghosts(self.builder, LAND)
        self.cam, self.scene, self._name = SimpleNamespace(fov=70.0), None, ""
        self.flood = Flood()
        self._tools()

    # ------------------------------------------------------------------ what the tools ask for
    keys = property(lambda self: self.game.ctl)
    stage = property(lambda self: self.game.walk._headset())
    yaw = property(lambda self: math.degrees(self.game.walk.yaw))
    pitch = property(lambda self: math.degrees(self.game.walk.pitch))

    def eye(self):
        """Where your eyes are, in your own axes."""
        w = self.game.walk
        return w.climber.at + np.array((0.0, 1.66 - w.low, 0.0))

    def _seat(self):
        o, m = self.stage.world.origin, np.eye(4)
        m[:3, :3], m[:3, 3] = self.game.walk.axes.T @ o[:3, :3], self.eye()
        return m

    # ------------------------------------------------------------------ where there's one
    def _find(self):
        sc = self.game.sc
        best = None
        for k in (*sc.rocks, *sc.moorings):
            r = sc.rock_kept(k)
            if r is not None and r.get("base"):
                far = ds.size(sc.rel(k.at)) - k.size / 2
                if far < SEEN * (1 + 2 * k.sea) and (best is None or far < best[0]):
                    best = far, k
        return best[1] if best is not None else None

    def step(self, dt):
        """Before the walk's own step: which base is about, and whether you're in it."""
        g, sc = self.game, self.game.sc
        if sc is not self.scene:
            self.clear()
            self.scene = sc
        if sc is None:
            return
        out = g.walk.out and g.walk.climber is not None
        if self.building and not (out and isinstance(g.walk.on, Rock)):
            self.done()
        k = self._find()
        base = sc.base_on(k) if k is not None else None
        if base is not self.base:                        # (another; or a friend has built on theirs)
            self._leave()
            if self.site is not None:
                self.site.clear()
            self.rock, self.base = k, base
            self.site = site.Site(base.building, None, self._sounds, _frame(base)) if base is not None else None
        sc.indoors = self.weighs = False
        sc.doorman = self
        if base is not None and not (sc.suited or sc.podded):
            g._tall()                                    # (and how wide she is: whether she'd go in)
        if base is None:
            return self.done()
        self.site.update(draw=False)
        if out and g.walk.on is k:
            far = base.far(sc.in_rock(k, (0.0, 0.0, 0.0)))
            if self.building or far < (AWAY if self.near else NEAR):
                self._come()
            else:
                self._leave()
        else:
            self._leave()
        air = base.air
        if air.step(dt, [(d.step, d.group) for d in self.site.doors.values() if d.kind != "lift" and d.share > OPEN]) \
                and self.near and g.t - self._hissed > 1.2:
            self._hissed = g.t
            g.sound(*(("splash", 0.4, 0.6) if k.sea else ("steam_hiss", 0.25, 1.3)))
        if self.near:
            p = self._own(1.0)
            kind = air.kind(p)
            sc.indoors = kind != "" and air.at(p) > 0.5
            self.weighs = (self._dry_shod(kind, sc.indoors) if k.sea else
                           kind not in ("", *hideout.WEIGHTLESS)) and not self.building
            self.site.step(dt, [g.walk.climber.p])
        elif any(d.want is not None for d in self.site.doors.values()):
            self.site.step(dt)

    _hissed, _stood = -9.0, False

    def _dry_shod(self, kind, air):
        """At sea: whether you walk. In the water you swim, and your jets lift you out of it, on to a deck."""
        high = self.rock.high + float(self._own(1.0)[1]) + self.base.at[1]
        up = self.game.walk.push[1] > 0.1
        if air:
            self._stood = kind not in hideout.WEIGHTLESS
        elif kind and high < 0 or high < (-0.1 if self._stood else 0.2):
            self._stood = False
        elif self._stood or not up or high > RISE:       # (once you're down you stay down)
            self._stood = True
        return self._stood

    def holds(self, q):
        """Whether a rock's the one whose base you're in, or by."""
        return q is not None and q is self.rock and self.base is not None and bool(self.base.building.steps) and \
            self.base.far(self.game.sc.in_rock(q, (0.0, 0.0, 0.0))) < NEAR

    # ------------------------------------------------------------------ a hangar's doors, for procibattle.hangaring
    def _high(self, key, step):
        if self.site is None or self.rock is None or self.rock.key != key:
            return []
        return [d for d in self.site.doors.values() if d.high and d.step == step]

    def share(self, key, step):
        some = self._high(key, step)
        return min(d.share for d in some) if some else None

    def send(self, key, step, to):
        for d in self._high(key, step):
            d.want = to
        if self._high(key, step):
            self.game.sound("lever", 0.45, 0.5)

    def _own(self, high, ahead=0.0):
        """A place so high over your feet, in the building's axes."""
        w = self.game.walk
        p = w.climber.p + (math.sin(w.yaw) * ahead, high, math.cos(w.yaw) * ahead)
        return tuple(p - self.site.base[:3, 3])

    def tight(self):
        """Whether you're in a crawlway, or about to be: you have to draw your legs in."""
        if not self.near:
            return False
        a = self.base.air
        return any(a.kind(self._own(h, d)) == "crawlway" for h in (0.6, 1.5) for d in (0.0, 0.8))

    def _sounds(self, name, volume=0.5, pitch=1.0, at=None):
        self.game.sound(name, volume, pitch)

    def _come(self):
        """You're by it: your axes are its axes, and it's really there."""
        if self.near:
            return
        w = self.game.walk
        R = matrix(self.base.q, (0.0, 0.0, 0.0))[:3, :3]
        w.level(R)
        m = np.eye(4)
        m[:3, 3] = R.T @ np.asarray(self.base.at)
        self.leaves = Leaves(w.world)
        self.site.settle(w.world, m, self.leaves)
        self.site.let(not self.building)
        self.near = True

    def _leave(self):
        """And you aren't any more (or the walk is over, and its world goes)."""
        if self.near:
            self.near = self.weighs = False
            self.site.settle(None, _frame(self.base))
            self.game.walk.world.leaves = self.leaves = None

    def off(self):
        """The walk's world is about to go."""
        if self.building:
            self.done()
        self._leave()
        if self.game.sc is not None:
            self.game.sc.indoors = False

    def clear(self):
        self.off()
        if self.site is not None:
            self.site.clear()
        self.rock = self.base = self.site = None

    # ------------------------------------------------------------------ doors, and what there is to use
    def before(self):
        """What a key would use: (words, what to do), or None."""
        w = self.game.walk
        if not self.near or self.building or w.climber.held:
            return None
        eye, way = self.eye(), w.look()
        d = self.site.door(eye, way) if self.stage is None else None
        if d is not None:
            words = "the lift" if d.kind == "lift" else f"{'shut' if d.share > 0.5 else 'open'} it"
            return words, lambda: self.site.touch(d)
        hit = self.base.building.ray(eye - self.site.base[:3, 3], way, 2.2)
        name = self.base.building.steps[hit[3]].name if hit is not None and hit[3] is not None else ""
        if name in ("helm", "console", "screen"):
            return ("the chart", lambda: self.game.open("Map")) if name == "helm" else \
                ("the pages", lambda: self.game.open(None))
        m = self.game.sc.walked                          # (your ship, in the hangar with you)
        if m is not None and m is self.game.sc.boards() and any(o is m for o, _ in w.also):
            return f"go aboard the {m.name}", lambda: self.game._claim(m)
        return None

    def use(self):
        """Whether there was anything."""
        got = self.before()
        if got is not None:
            got[1]()
        return got is not None

    # ------------------------------------------------------------------ building
    def build(self):
        """Begins to (and founds one, if there's none), or is done with it."""
        if self.building:
            return self.done()
        g, sc, w = self.game, self.game.sc, self.game.walk
        k = w.on
        if not isinstance(k, Rock) or g.stones.shape(k) is None:
            return self._no("There's nothing here to build on: go to an asteroid, or a base of yours")
        b = sc.base_on(k)
        if b is not None and b.by:
            return self._no(f"It's {b.by}'s: only they build here")
        if b is not None and (b.building.steps or k.sea):
            p = sc.in_rock(k, (0.0, 0.0, 0.0))
            far = b.far(p) if b.building.steps else ds.size(p)
            if far > WALKS:
                return self._no(f"{b.name.capitalize()} is {far:.0f} m from here" + ("" if k.sea else ", on this rock"))
        else:
            why = sc.may_found(k)
            spot = self._ground(k) if not why else None
            if why or spot is None:
                return self._no(why or "Look at the rock where it's to stand, from nearer")
            new = b is None
            b = sc.found_base(k, *spot, b.name if b is not None else self._called(), free=not new)
            if b is None:
                return self._no("Not here")
            if new:
                g.note(f"{hideout.COST} t of construction supplies for it. It's yours to build")
        self.building = True
        self.step(0.0)
        if self.base is not b:                           # (there's a nearer one)
            self.building = False
            return self._no("Not here")
        self.builder.begin(b.building)
        self.builder.deck, self._name = seaholds.DECK if k.sea and k.floating else 0.0, b.name
        self.site.let(False)
        self._both = self._mouse = None
        g.ctl.unlock()
        g.sound("ui_click", 0.4, 1.2)
        g.did("build")
        return None

    def _no(self, words):
        self.game.say(words)
        self.game.sound("ui_error", 0.3)

    def _called(self):
        had = {name for s in range(len(self.game.u.systems)) for _, name, _ in self.game.sc.bases(s)}
        return next(n for n in ("hideout", *(f"hideout {i}" for i in range(2, 999))) if n not in had)

    def _ground(self, k, most=POINTS):
        """Where you look at it: (the place, a quaternion), in the rock's axes; or None."""
        g, w = self.game, self.game.walk
        work, F = g.stones.shape(k).work, w.F
        p = np.asarray(g.sc.in_rock(k, (0.0, 0.0, 0.0)), float)
        eye, way = p + F @ (0.0, 0.66, 0.0), F @ w.look()
        far = work.meets(eye, way, most)
        inside = float(work.whole(p)[0]) < -1.5          # (in a tunnel you know which way's up yourself)
        if far is None and not inside:
            return None
        at = eye + way * far if far is not None else p
        if inside:
            up = F @ (0.0, 1.0, 0.0)
            if far is not None and abs(float(way @ up)) < 0.7:       # (a wall: on the floor before it, then)
                d = work.meets(p, -up, POINTS)
                at = p - up * (d if d is not None else 1.0)
        else:
            e = np.eye(3) * 1.5
            up = work.whole(at + e) - work.whole(at - e)
            up = up / max(1e-9, float(np.linalg.norm(up)))
        ahead = way - up * float(way @ up)
        if np.linalg.norm(ahead) < 0.05:
            ahead = F @ (0.0, 1.0, 0.0) - up * float((F @ (0.0, 1.0, 0.0)) @ up)
        return tuple(map(float, at)), ds.facing(tuple(map(float, -ahead)), tuple(map(float, up)))

    def done(self):
        """Down on your feet again."""
        if not self.building:
            return
        self.builder.drop()
        self.building = False
        if self.site is not None:
            self.site.let(True)
        s = vr.stage(self.game.gl)
        if s is not None and self.tools in s.more:
            s.more, s.strip = [], 0
        c = self.game.walk.climber
        if c is not None:
            for _ in range(40):                          # (out of whatever you'd be in the middle of)
                if c._room(c.p):
                    break
                c.p = c.p + (0.0, 0.25, 0.0)
            c.v = np.zeros(3)
        self.game.sound("ui_click", 0.4, 0.9)

    def play(self, dt):
        """The player's hands, while building."""
        g, k, s = self.game, self.keys, self.stage
        typing = imgui.get_io().want_text_input
        if "escape" in k.tapped:
            return self.builder.drop() if self.builder.busy else self.done()
        if k.tap("b") and not typing:
            return self.done()
        t = 2.6 / max(300.0, k.pad.size[1])
        dx, dy = [v * t for v in self.looked()] if self.by_mouse else g._turning()
        x, z = (0.0, 0.0) if typing else g._moves()
        up = 0.0 if typing else k.axis(("q", "page_down"), ("x", "page_up", "space"))
        if s is not None:
            y = s.hands[1].stick[1]
            up += y if abs(y) > 0.35 and s.hands[1].on is None else 0.0
            self._on_arm(s)
        g.walk.hands(dx, dy, x, up, z, 0.0, k.down("shift_l", "shift_r"), False)
        if not self.near:
            return
        w, h = g.shape
        self.use_tool(SimpleNamespace(width=w, height=h), np.linalg.inv(self.site.base), typing)
        if self.builder.changed:
            self.builder.changed = False
            self._built()

    def _built(self):
        for good, n in _rows(self.game.sc.base_done(self.rock)):
            self.game.note(f"{n:.1f} t of {good} out of the rock")

    # ------------------------------------------------------------------ windows
    def hud(self, f):
        """While building: the tools, and a few words."""
        g, s = self.game, self.stage
        if s is not None:
            if self.tools in s.more and s._strip >= tools.CARD[0]:
                self.panel.window((s.size[0] + tools.EDGE, 0, tools.CARD[0] - tools.EDGE, self.tools.area[3]), 23.0)
            return
        *at, em = self._beside(f)
        if self.panel.window(at, em, "Done building"):
            self.done()
        if not self.by_mouse:
            dl = imgui.get_background_draw_list()
            dl.add_circle((f.width / 2, f.height / 2), 7.0, imgui.color_u32(1, 1, 1, 0.8), 20, 2.0)
        elif not self.builder.busy and len(self.builder.b.steps) < 4:
            k = em / 16
            g.prompt(imgui.get_background_draw_list(), "Right button: look      W A S D, Q and X: move      R: turn", k)

    def _page(self, size, wide):
        """The tools' last page: what it's called, how high you work, and its air."""
        b = self.builder
        imgui.set_next_item_width(wide * 0.62)
        _, self._name = imgui.input_text("Name", self._name)
        if self._name.strip() and self._name != b.b.name and imgui.button("Call it that", (-1, size * 1.9)):
            b.b.name = self._name = joinery._label(self._name) or b.b.name
            self._built()
        imgui.set_next_item_width(wide * 0.62)
        moved, v = imgui.slider_float("Ground", b.deck, -30.0, 30.0, f"{b.deck:+.2f} m")
        if moved:
            b.deck = float(b.on_grid(v))
        sea = self.rock is not None and self.rock.sea
        imgui.text_wrapped("How high you build from: below nothing, it's in the rock, and rooms make their own space"
                           if not sea else f"How high you build from: the water's face is at {-self.rock.high:+.0f} m")
        if not b.b.steps and imgui.button("A room and its airlock", (-1, size * 1.9)):
            steps = hideout.first().steps
            if b._all([*steps]):
                b.sound("piece_tap", 0.6)
        if any(s.name == "hangar" for s in b.b.steps):
            imgui.text_wrapped("Ships that fit come in by a hangar's door that leads outside from a room: ask from "
                               "your seat. They need a clear way to it")
        self._docks(size)
        air = self.base.air if self.base is not None else None
        if air is not None and air.rooms:
            n = sum(a > 0.5 for a in air.full)
            imgui.text_wrapped(f"Air in {n} of {len(air.rooms)}" if n < len(air.rooms) else "There's air in all of it")
            if n < len(air.rooms):
                imgui.text_wrapped(("Water's in the rest, by" if sea else "It's lost by") +
                                   " what's open to the outside: a hatch, a door of a house, or a hole")
        elif b.b.steps:
            imgui.text_wrapped("There's air in rooms, corridors and airlocks: what's under Ship and base")

    def _docks(self, size):
        """The first of a station on this rock (procibattle.anchorage): a dock, where you look."""
        sc, k = self.game.sc, self.rock
        if k is None or k.sea or not self.builder.b.steps:
            return
        p = sc.station_on(k)
        if p is not None:
            imgui.text_wrapped(f"{p.name} stands on this rock: its parts have a page of their own")
            return
        for kind in anchorage.FIRST:
            m, why = anchorage.PARTS[kind], sc.may_anchor(k, kind)
            imgui.begin_disabled(bool(why))
            if imgui.button(f"{m['name']}, where you look", (-1, size * 1.9)):
                self.anchor(kind)
            imgui.end_disabled()
            imgui.text_wrapped(why or f"{m['about']}. " + ", ".join(
                f"{math.ceil(n)} t {GOODS[g][0].lower()}" for g, n in self.game.u.cost_of_part(kind).items()))

    def anchor(self, kind="dock"):
        """Begins a dock on the rock, where you look. Its Place, or None."""
        g, k = self.game, self.rock
        spot = self._ground(k, FAR)
        if spot is None:
            return self._no("Look at the rock where it's to stand")
        why = g.sc.may_anchor(k, kind, spot[0])
        p = g.sc.anchor(k, kind, spot[0]) if not why else None
        if p is None:
            return self._no(why or "Not there")
        g.note(f"{p.name} is begun. It's built out of the holds of your ships that are near")
        g.sound("arc_weld", 0.4)
        g.did("part", 1)
        return p

    # ------------------------------------------------------------------ the picture
    def _back(self, E):
        """From the building's world to the picture."""
        sc, k = self.game.sc, self.rock
        m = matrix(sc.turned(k), ds.sub(sc.rel(k.at), E))
        if self.near:
            F = np.eye(4)
            F[:3, :3] = self.game.walk.F
            m = m @ F
        return m

    def _hollows(self, back):
        """Rooms the sea's face would go through, if there weren't air in them: for planet_view."""
        air, high, out = self.base.air, self.rock.high, []
        for (i, void), full in zip(air.rooms, air.full):
            s = self.base.building.steps[i]
            x, y, z = s["size"]
            m = self.site.base @ s.matrix
            lo = float(m[1, 3]) + high
            if full > 0.5 and abs(float(m[1, 1])) > 0.9 and lo < 0 < lo + y:
                box = np.diag((x / 2 - 0.02, y / 2, z / 2 - 0.02, 1.0))
                box[1, 3] = y / 2
                out.append(np.linalg.inv(back @ m @ box))
        return out

    def rows(self, v):
        """Into a cosmos_view.Picture: what stands there, and its lamps."""
        if v.pv is not None:
            v.pv.hollows = ()
        if self.site is None or self.scene is not self.game.sc:
            return
        self.site.update()
        back = self._back(v.E)
        for d in {d.step: d for d in self.site.doors.values() if d.high and d.share > 0.02}.values():
            s = self.base.building.steps[d.step]         # (whose field is there while it's open)
            if s["kind"] == "shielded":
                x, y, _ = s["size"]
                up = np.eye(4)
                up[1, 3] = y * d.share / 2
                M = back @ self.site.base @ s.matrix @ up
                v.veil.add(M, x, y * d.share, 1.0, tuple(-p for p in v.E) if self.near else None,
                           v._crossed(self.game, ("base", d.step), M, x, y * d.share))
        v.outs += self.site.rows(back)
        if self.rock.sea and v.pv is not None:
            v.pv.hollows = self._hollows(back)
        if self.rock.sea and self.rock.high < 0:
            v.outs += self.flood.rows(self.base, back @ self.site.base)
        if ds.size(tuple(back[:3, 3])) < 600.0 + self.rock.size:
            for p, colour, reach in self.site.lamps((0.0, 0.0, 0.0)):
                v.lamps.append(((back @ (*p, 1.0))[:3], colour, reach))

    def draw(self, v, E, near, far):
        """The tools' own, over the rest. v: a hifi_view.View that's begun."""
        if self.building and self.near:
            self.ghosts.draw(v, self._back(E) @ self.site.base, self._beam if self.stage is not None else None, near,
                             far, True)


def _rows(got):
    return [(g, n) for g, n in got.items() if g and n > 0.05]


def _frame(base):
    """Where a base stands in its rock's axes: 4x4."""
    return matrix(base.q, base.at)


__all__ = ["Hideout"]
