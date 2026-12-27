"""The screen of a 2D strategy battle (procibattle.warfront), with everything a player needs: choosing and ordering
troops with fingers, a mouse and keys or a gamepad, the command card, the little map, groups, alarms and voices. The
example Skarnfall and the Game Maker's strategy games are both this.

    v = war_view.WarView(view, ctl)
    loader = procgen.Loader(v.lay_out(world, me), "The battle")     # then v.arrive()
    v.play(dt)                          # each frame of play: hands and time
    v.draw_world(f, dt); ui.new_frame(f); v.hud(f); ui.render()
    v.send(cmd)                         # everything the player does goes through here: a game with friends has its own

A battle's people and rules are the world's own; this only asks it things and gives it commands.
"""
import math

from andopy_gui import hud as hudkit
from andopy_gui import imgui, rumble
from andopy_gui.maker import war_scene, war_sound
from andopy_gui.maker.war_art import SIN
from procibattle.warfront import BUILDINGS, DT, FACTIONS, KINDS, STUDIES, TRICKS, UNITS

KEYS = "qwertasdfgzxcvb"
SHIFTED = {
    "exclam": 1, "at": 2, "numbersign": 3, "dollar": 4, "percent": 5, "asciicircum": 6, "ampersand": 7, "asterisk": 8,
    "parenleft": 9
}
PADS = {
    "x": ("mouse3", "Order"), "y": ("F2", "Whole army"), "b": ("Escape", "Back"), "lb": ("Tab", "Idle hands"),
    "rb": ("Shift_L", "One after another"), "up": ("1", "Group 1"), "left": ("2", "Group 2"), "down": ("3", "Group 3"),
    "right": ("space", "Last alarm"), "start": ("p", "Pause")
}
NEAR, FAR = 13.0, 52.0  # how close and how far the camera goes: cells across a square screen
HOLD = 0.32  # seconds a finger rests before it draws a box
PANEL = (0.055, 0.075, 0.105)
EDGE = (90, 130, 175)
MOODS = {"poor": "Not enough ore", "gas": "Not enough gas"}
TIPS = {"light": "light", "armoured": "armoured", "massive": "massive", "structure": "buildings"}


def clock(t):
    return f"{int(t) // 60}:{int(t) % 60:02d}"


class WarView:

    def __init__(self, view, ctl, ppc=None, colours=None, own=lambda region: region):
        """own: a game's own way of keeping what's on its touch layer (maker/stages.py)."""
        self.view, self.ctl = view, ctl
        self.scene = war_scene.Scene(ppc or 48, colours or war_scene.COLOURS)
        self.sound = None
        self.w, self.me = None, 0
        self.zoom, self.cam = 27.0, [0.0, 0.0]
        self.voice_mode, self.music_on, self.volume = "speak", True, 1.0
        self.frame = None
        self.speed = 1.0
        self.quiet = False  # nobody's hands are on it: a battle that's only a picture
        self.fingers = {}
        own(ctl.pad.on_touch(down=self._down, move=self._move, up=self._up, name="battle"))
        self.marks = []  # places to show all the while: [(x, y, how wide, colour), ...]
        ctl.pads.bind(PADS, pointer=True, stick_keys=("Up", "Left", "Down", "Right"))
        self.reset()

    # ------------------------------------------------------------------------------------------- setting out

    def reset(self):
        self.chosen, self.groups = [], {}
        self.arm = None  # what a click on the field will do: ("move",), ("build", kind), ("trick", name)...
        self.building = False  # the card shows what a worker can build
        self.put = None  # where a building's being tried, for fingers
        self.box = self.resting = None
        self.boxing = self.queueing = False
        self.acc = 0.0
        self.note, self.note_t = "", 0.0
        self.alarm, self.alarm_t, self.struck = None, -99.0, -99.0
        self.flashes = []  # on the little map: [x, y, t, colour]
        self.last_tap = (0.0, None)
        self.t = 0.0
        self.danger = 0.0
        self.tip = None
        self.said_goal = {}
        self.finger_map = False

    def lay_out(self, world, me=0, share=(0.0, 1.0)):
        """Makes what the battle needs: a generator for procgen.Loader."""
        yield from self.scene.lay_out(world, me, share)
        self.w, self.me = world, me

    def arrive(self, resumed=False):
        """The battle's there: the camera goes home."""
        self.reset()
        w = self.w
        if self.sound is not None:
            self.sound.stop()
        self.sound = war_sound.Sounds(w, self.me, self.voice_mode, self.music_on)
        self.sound.volume = self.volume
        homes = [t for t in w.of(self.me) if t.spec.get("home")] or w.of(self.me)
        x, y = (homes[0].x, homes[0].y) if homes else (w.n / 2, w.n / 2)
        self.go(x, y + 1.5)
        for e in w.pop_events():
            self.heard(e)
        if not resumed:
            self.sound.tell("start")

    def stop(self):
        if self.sound is not None:
            self.sound.stop()
            self.sound = None

    # ------------------------------------------------------------------------------------------- where things are

    def spread(self):
        """How many cells there are across the screen, and down."""
        f = self.frame
        k = math.sqrt(f.width / max(1, f.height)) if f else 1.3
        return self.zoom * k, self.zoom / k

    @property
    def eye(self):
        return (self.cam[0], self.cam[1], self.spread()[0])

    def flat(self, px, py):
        """The point of the picture under a point of the screen."""
        a, d = self.spread()
        f = self.frame
        return self.cam[0] + (px / f.width - 0.5) * a, self.cam[1] + (py / f.height - 0.5) * d

    def screen(self, fx, fy):
        a, d = self.spread()
        f = self.frame
        return ((fx - self.cam[0]) / a + 0.5) * f.width, ((fy - self.cam[1]) / d + 0.5) * f.height

    def place(self, px, py):
        """The place on the field under a point of the screen."""
        x, y = self.scene.ground.under(*self.flat(px, py))
        n = self.w.n
        return min(n - 1.0, max(1.0, x)), min(n - 1.0, max(1.0, y))

    def go(self, x, y):
        self.cam[:] = self.scene.ground.flat(x, y)
        self._bound()

    def _bound(self):
        n = self.w.n
        a, d = self.spread()  # (a little dark round the edge, and room for the panels below)
        for i, (lo, hi) in enumerate(((a * 0.4, n - a * 0.4), (d * 0.38, n * SIN - d * 0.14))):
            self.cam[i] = (lo + hi) / 2 if lo > hi else min(hi, max(lo, self.cam[i]))

    def _zoom(self, k, at=None):
        was = self.flat(*at) if at and self.frame else None
        self.zoom = min(FAR, max(NEAR, self.zoom * k))
        if was:
            now = self.flat(*at)
            self.cam[0] += was[0] - now[0]
            self.cam[1] += was[1] - now[1]
        self._bound()

    # ------------------------------------------------------------------------------------------- what's chosen

    @property
    def side(self):
        return self.w.sides[self.me]

    def things(self):
        """Everything chosen that's still there."""
        got = self.w.things
        return [got[i] for i in self.chosen if i in got]

    def mine(self):
        return [t for t in self.things() if t.owner == self.me]

    def choose(self, ids, add=False, quiet=False):
        """Chooses things. add: beside those that are chosen, or no longer if they are."""
        got = self.w.things
        ids = [i for i in ids if i in got]
        if add:
            if len(ids) == 1 and ids[0] in self.chosen:
                self.chosen.remove(ids[0])
                return
            ids = self.chosen + [i for i in ids if i not in self.chosen]
        units = [i for i in ids if got[i].spec["unit"] and got[i].owner == self.me]
        self.chosen = units or ids[:12] if len(ids) > 1 else ids  # (troops before buildings, never both)
        self.arm, self.building, self.put = None, False, None
        if self.chosen and not quiet:
            t = max(self.things(), key=lambda t: (t.owner == self.me, t.spec["supply"] if t.spec["unit"] else 0))
            if t.owner == self.me and self.sound is not None:
                self.sound.answer(t.kind, "select")

    def on_screen(self, kind):
        """Everybody of a kind that's in sight."""
        a, d = self.spread()
        x, y = self.cam
        got = self.scene.among(x - a / 2, y - d / 2, x + a / 2, y + d / 2)
        return [i for i in got if self.w.things[i].kind == kind]

    def army(self):
        return [u.id for u in self.w.units(self.me) if not u.spec.get("worker")]

    def idlers(self):
        return [u.id for u in self.w.units(self.me) if u.spec.get("worker") and not u.orders]

    # ------------------------------------------------------------------------------------------- telling them

    def send(self, cmd):
        """Has a command of the player's carried out."""
        self.did(self.me, cmd, self.w.do(self.me, cmd))

    def did(self, side, cmd, why):
        """A command has been carried out (or not: why)."""
        if side == self.me and why:
            self.no(why)

    def no(self, why):
        self.say(why)
        s = self.sound
        if s is None:
            return
        s.play("ui_error", 0.35, rest=0.2)
        event = "poor" if why == "Not enough ore" else "gas" if why == "Not enough gas" else "supply" if \
            "supply" in why.lower() else None
        if event:
            s.tell(event)

    def say(self, text, seconds=2.6):
        self.note, self.note_t = text, seconds

    def order(self, order, queue=None, answer="move", ids=None):
        us = [t.id for t in self.mine() if t.spec["unit"]] if ids is None else ids
        if not us:
            return
        queue = self.together() if queue is None else queue
        self.send(dict(do="order", ids=us, order=order, queue=queue))
        t = self.w.things.get(us[0])
        if t is not None and answer and self.sound is not None:
            self.sound.answer(t.kind, answer)

    def together(self):
        """Whether orders are to be done one after another."""
        return self.queueing or self.ctl.down("shift_l", "shift_r")

    def order_at(self, px, py, slack=0.0):
        """What a right click means there."""
        fx, fy = self.flat(px, py)
        hit = self.scene.pick(fx, fy, slack)
        x, y = self.place(px, py)
        self.order_on(hit, x, y)

    def order_on(self, hit, x, y):
        w, mine = self.w, self.mine()
        t, node = w.things.get(hit), w.nodes.get(hit)
        units = [u for u in mine if u.spec["unit"]]
        ping = self.scene.ping
        if not units:
            homes = [b for b in mine if b.spec.get("makes")]
            for b in homes:
                cmd = dict(do="rally", id=b.id, x=x, y=y)
                if node is not None or t is not None and t.owner == self.me and t.id != b.id:
                    cmd = dict(do="rally", id=b.id, on=hit)
                elif t is not None and t.id == b.id:
                    cmd = dict(do="rally", id=b.id)
                self.send(cmd)
            if homes:
                ping(x, y, (0.9, 0.9, 0.4))
                self.sound.play("ui_click", 0.4)
            return
        workers = [u.id for u in units if u.spec.get("worker")]
        if node is None and t is not None and t.owner == self.me and t.spec.get("taps") and workers:
            node = next((k for k in w.nodes.values() if k.tap == t.id), None)
            if t.built < 1.0:
                node = None
        if node is not None and workers:
            self.order(["gather", node.id])
            ping(*node.centre, (0.4, 0.9, 1.0), 2.4)
        elif t is not None and not w.ally(self.me, t.owner):
            self.order(["kill", t.id], answer="attack")
            ping(t.x, t.y, war_scene.FOE, 2.2 * t.spec["size"] + 0.4)
        elif t is not None and t.owner == self.me and t.id not in self.chosen:
            menders = [u.id for u in units if u.spec.get("mends")]
            if menders and t.hp < t.spec["hp"] and (not t.spec["unit"] or t.has("machine")):
                self.order(["mend", t.id], ids=menders)
            elif t.spec["unit"]:
                self.order(["follow", t.id])
            else:
                self.order(["move", x, y])
            ping(t.x, t.y, wide=2.2 * t.spec["size"] + 0.4)
        else:
            self.order(["move", x, y])
            ping(x, y)

    def use(self, px, py, slack=0.0):
        """Does what's armed at a point of the screen."""
        arm, w = self.arm, self.w
        fx, fy = self.flat(px, py)
        x, y = self.place(px, py)
        hit = self.scene.pick(fx, fy, slack)
        t = w.things.get(hit)
        what = arm[0]
        keep = self.together()
        if what == "build":
            self._lay(x, y)
            return
        if not keep:
            self.arm = None
        if what == "attack":
            if t is not None and not w.ally(self.me, t.owner):
                self.order(["kill", hit], answer="attack")
                self.scene.ping(t.x, t.y, war_scene.FOE, 2.2 * t.spec["size"] + 0.4)
            else:
                self.order(["attack", x, y], answer="attack")
                self.scene.ping(x, y, war_scene.FOE)
        elif what in ("move", "patrol"):
            self.order([what, x, y])
            self.scene.ping(x, y)
        elif what in ("rally", "gather", "smart", "mend"):
            self.order_on(hit, x, y)
        elif what == "out":
            ok = t is not None and t.owner == self.me and t.kind in ("beacon", "core")
            for b in self.mine():
                if b.spec.get("makes"):
                    self.send(dict(do="out", id=b.id, at=t.id if ok else 0))
            self.say("New units come out there" if ok else "New units come out at the door")
        elif what == "trick":
            s = TRICKS[arm[1]]
            if s["on"] == "ground":
                self.order(["trick", arm[1], x, y])
                self.scene.ping(x, y, (0.8, 0.6, 1.0), 2 * s.get("splash", 0.7))
            elif t is None:
                self.no("Not on that")
            else:
                self.order(["trick", arm[1], hit])
                self.scene.ping(t.x, t.y, (0.8, 0.6, 1.0), 2.4 * t.spec["size"])

    # -- building

    def _spot(self, kind, x, y):
        """Where a building would stand, tried at a place: near a vent, if it needs one."""
        if BUILDINGS[kind]["taps"]:
            near = [k for k in self.w.nodes.values() if k.kind == "vent" and self.w.known(self.me, *k.centre)]
            if near:
                k = min(near, key=lambda k: (k.centre[0] - x)**2 + (k.centre[1] - y)**2)
                if (k.centre[0] - x)**2 + (k.centre[1] - y)**2 < 16:
                    return k.centre
        return x, y

    def _builder(self):
        return next((t.id for t in self.mine() if t.spec.get("worker")), 0)

    def _lay(self, x, y):
        kind = self.arm[1]
        x, y = self._spot(kind, x, y)
        why = self.w.cant_build(self.me, kind, x, y, builder=self._builder())
        if why:
            self.no(why)
            return
        workers = [t for t in self.mine() if t.spec.get("worker")]
        if not workers:
            self.arm = None
            return
        # whoever's nearest and hasn't a building to go to already
        u = min(workers, key=lambda u: (bool(u.orders and u.orders[0][0] == "build"), (u.x - x)**2 + (u.y - y)**2))
        self.order(["build", kind, x, y], ids=[u.id], queue=self.together() or
                   bool(u.orders and u.orders[0][0] == "build"))
        self.put = None
        if not self.together():
            self.arm, self.building = None, False

    # ------------------------------------------------------------------------------------------- the command card

    def card(self):
        """What can be done with what's chosen: [item or None] for each of fifteen places. An item is a dict: icon,
        title, about, cost (ore, gas, supply), off (why it can't be done now), act (a function), lit (it's what's armed)."""
        slots = [None] * 15
        mine, w = self.mine(), self.w
        if not mine or w.over:
            return slots

        def item(k, icon, title, about, act, cost=None, off="", lit=False, n=0):
            slots[k] = dict(icon=icon, title=title, about=about, act=act, cost=cost, off=off, lit=lit, n=n)

        def arming(*arm):

            def act():
                self.arm = None if self.arm == arm else arm
                self.put = None

            return act

        armed = self.arm or ("", )
        if self.arm is not None:
            item(14, "cancel", "Cancel", "", self.cancel)
        if mine[0].spec["unit"]:
            workers = [t for t in mine if t.spec.get("worker")]
            if self.building and workers:
                kinds = [k for k, s in BUILDINGS.items() if s["people"] == self.side.people]
                kinds = [k for k in kinds if self.side.limit is None or k in self.side.limit]
                for i, k in enumerate(kinds[:13]):
                    s = BUILDINGS[k]
                    off = w.lacks(self.me, k) or self._poor(s["ore"], s["gas"])
                    item(i, k, s["title"], s["about"], arming("build", k), (s["ore"], s["gas"], 0), off,
                         armed == ("build", k))
                item(14, "cancel", "Back", "", self.cancel)
                return slots
            item(0, "move", "Move", "Go there, whatever's on the way.", arming("move"), lit=armed == ("move", ))
            item(1, "stop", "Stop", "Drop everything.", lambda: self.order(["stop"], False))
            item(2, "hold", "Hold", "Stay put, and shoot what comes near.", lambda: self.order(["hold"], False))
            item(3, "patrol", "Patrol", "Back and forth between here and there.", arming("patrol"),
                 lit=armed == ("patrol", ))
            item(5, "attack", "Attack", "Go there, and fight whatever's on the way.", arming("attack"),
                 lit=armed == ("attack", ))
            if workers:
                item(4, "build", "Build", "Something new.", self._build_page)
                item(6, "gather", "Gather", "Ore, or gas from a building on a vent.", arming("gather"),
                     lit=armed == ("gather", ))
                if any(u.load for u in workers):
                    item(7, "return", "Bring it home", "Take what they have to a base.", lambda: self.order(["return"]))
                if any(u.spec.get("mends") for u in workers):
                    item(8, "mend", "Mend", "Machines and buildings, for a little ore.", arming("mend"),
                         lit=armed == ("mend", ))
            tricks = []
            for t in mine:
                tricks += [k for k in t.spec["tricks"] if k not in tricks and not TRICKS[k].get("auto")]
            for i, k in enumerate(tricks[:4]):
                s = TRICKS[k]
                us = [t for t in mine if k in t.spec["tricks"]]
                off = self._trick_off(us, k)
                about = s["about"] + (f" Takes {s['energy']} energy." if s.get("energy") else "")
                if s["on"] in ("self", "mode"):
                    out = s["on"] == "mode" and all(t.mode == k for t in us)
                    item(10 + i, k if k != "mend" else "mend_trick",
                         ("Leave " if out else "") + s["title"].lower() if out else s["title"], about,
                         lambda k=k: self.order(["trick", k]), off=off, lit=out)
                else:
                    item(10 + i, k if k != "mend" else "mend_trick", s["title"], about, arming("trick", k), off=off,
                         lit=armed == ("trick", k),
                         n=sum(1 for t in us if t.energy >= s.get("energy", 0)) if s.get("energy") else 0)
            return slots
        b = mine[0]
        same = [t for t in mine if t.kind == b.kind]
        if b.built < 1.0:
            item(14, "cancel", "Give it up", "Three quarters of what it cost comes back.", lambda: self._salvage([b]))
            return slots
        for i, k in enumerate(b.spec.get("makes", ())):
            if self.side.limit is not None and k not in self.side.limit:
                continue
            s = UNITS[k]
            at = min(same, key=lambda t: (len(t.queue), t.id))
            off = w.cant_make(self.me, at, k)
            n = sum(1 for t in same for q in t.queue if q[0] == k)
            item(i, k, s["title"], s["about"] + self._figures(k), lambda k=k: self._make(k),
                 (s["ore"], s["gas"], s["supply"] * s["count"]), off, n=n)
        for i, k in enumerate(b.spec.get("studies", ())):
            if self.side.limit is not None and k not in self.side.limit:
                continue
            s, level = STUDIES[k], w.level_of(self.me, k)
            if level >= s["levels"]:
                continue
            ore, gas = w.cost(k, self.me)
            title = s["title"] + (f" {level + 1}" if s["levels"] > 1 else "")
            item(5 + i, k, title, s["about"], lambda k=k: self._study(k), (ore, gas, 0), w.cant_study(self.me, b, k))
        if b.spec.get("makes"):
            item(10, "rally", "Meet at", "Where those it makes go first.", arming("rally"), lit=armed == ("rally", ))
        if self.side.people == "lattice" and b.spec.get("makes") and not b.spec.get("home"):
            item(11, "out", "Come out at", "A beacon, or the core, for those it makes to appear by.", arming("out"),
                 lit=armed == ("out", ))
        share = FACTIONS[self.side.people]["salvage"]
        item(13, "salvage", "Salvage", f"Take it down, for {share:.0%} of what it cost.", lambda: self._salvage(same))
        if self.arm is None and any(t.queue for t in same):
            item(14, "cancel", "Take back", "The last of what it was told to make.", self._undo)
        return slots

    def _figures(self, kind):
        s = UNITS[kind]
        w = s["weapon"]
        out = f"\n{s['hp']} health" + (f", {s['shield']} shield" if s["shield"] else "") + \
            (f", armour {s['armour']}" if s["armour"] else "")
        if w is not None:
            hits = {"both": "ground and air", "ground": "ground only", "air": "air only"}[w["hits"]]
            out += f"\n{w['title']}: {w['dmg']} every {w['cool']:g} s, {hits}"
            for tag, more in w["bonus"].items():
                out += f", {more} more to {TIPS.get(tag, tag)}"
        return out

    def _poor(self, ore, gas):
        return "Not enough ore" if self.side.ore < ore else "Not enough gas" if self.side.gas < gas else ""

    def _trick_off(self, us, k):
        s, w = TRICKS[k], self.w
        why = ""
        for u in us:
            if s.get("study") and u.kind not in s.get("free", ()) and not w.level_of(self.me, s["study"]):
                why = "That has to be studied first"
            elif u.energy < s.get("energy", 0):
                why = "Not enough energy"
            elif u.cools.get(k, 0) > w.t:
                why = "Not yet"
            else:
                return ""
        return why

    def _build_page(self):
        self.building, self.arm = True, None

    def cancel(self):
        """One step back. False if there's nothing to go back from."""
        if self.arm is not None:
            self.arm = self.put = None
        elif self.building:
            self.building = False
        elif self.chosen:
            self.chosen = []
        else:
            return False
        return True

    def _make(self, kind):
        same = [t for t in self.mine() if kind in t.spec.get("makes", ()) and t.built >= 1.0]
        if same:
            at = min(same, key=lambda t: (len(t.queue), t.id))
            self.send(dict(do="make", id=at.id, what=kind))

    def _study(self, what):
        b = next((t for t in self.mine() if what in t.spec.get("studies", ())), None)
        if b is not None:
            self.send(dict(do="study", id=b.id, what=what))

    def _undo(self):
        queued = [t for t in self.mine() if t.queue]
        if queued:
            self.send(dict(do="undo", id=max(queued, key=lambda t: len(t.queue)).id))

    def _salvage(self, them):
        for t in them[:1]:
            self.send(dict(do="salvage", id=t.id))

    def press(self, item):
        """A button of the card."""
        if item is None:
            return
        if item["off"]:
            self.no(item["off"])
            return
        if self.sound is not None:
            self.sound.play("ui_click", 0.3, rest=0.03)
        item["act"]()

    # ------------------------------------------------------------------------------------------- fingers and mouse

    def _down(self, f):
        self.fingers[f.id] = f
        if self.quiet or self.w is None or self.frame is None:
            return
        self.resting = (f.id, self.t) if len(self.fingers) == 1 else None
        self.box = None
        if len(self.fingers) == 1 and self.arm is None and (self.ctl.mouse or self.boxing or self.ctl.pads.active):
            self.box = [f.x, f.y, f.x, f.y]

    def _move(self, f):
        if self.quiet or self.w is None or self.frame is None or f.id not in self.fingers:
            return
        far = math.hypot(f.dx, f.dy) > 12 * self.ctl.pad.scale
        if len(self.fingers) == 2:  # a pinch, and both together
            a, b = self.fingers.values()
            now = math.hypot(a.x - b.x, a.y - b.y)
            before = math.hypot(a._px - b.x, a._py - b.y) if f is a else math.hypot(a.x - b._px, a.y - b._py)
            across, down = self.spread()
            self.cam[0] -= (f.x - f._px) / 2 / self.frame.width * across
            self.cam[1] -= (f.y - f._py) / 2 / self.frame.height * down
            if now > 1 and before > 1:
                self._zoom(before / now, ((a.x + b.x) / 2, (a.y + b.y) / 2))
            self.box = self.resting = None
            return
        if far:
            self.resting = None
        if self.box is not None:
            self.box[2:] = [f.x, f.y]
        elif far and not self.ctl.mouse:
            across, down = self.spread()
            self.cam[0] -= (f.x - f._px) / self.frame.width * across
            self.cam[1] -= (f.y - f._py) / self.frame.height * down
            self._bound()

    def _up(self, f):
        self.fingers.pop(f.id, None)
        box, self.box, self.resting = self.box, None, None
        if self.quiet or self.w is None or self.frame is None or getattr(f, "cancelled", False):
            return
        moved = math.hypot(f.dx, f.dy) > 12 * self.ctl.pad.scale
        if self.fingers:
            return
        if box is not None and moved:
            a, b = self.flat(box[0], box[1]), self.flat(f.x, f.y)
            ids = self.scene.among(*a, *b)
            if ids or not self.ctl.down("shift_l", "shift_r"):
                self.choose(ids, self.ctl.down("shift_l", "shift_r"))
            self.boxing = False
        elif not moved:
            self.tap(f.x, f.y)

    def tap(self, px, py):
        """A tap or a left click."""
        fine = self.ctl.mouse or self.ctl.pads.active
        slack = 0.0 if fine else 14 * self.ctl.pad.scale / self.frame.width * self.spread()[0]
        if self.arm is not None:
            if self.arm[0] == "build" and not fine:  # a finger puts it down, and once more to build it there
                x, y = self._spot(self.arm[1], *self.place(px, py))
                was = self.put
                self.put = (x, y)
                if was and self.w.spot(self.arm[1], *was) == self.w.spot(self.arm[1], x, y):
                    self._lay(x, y)
                return
            self.use(px, py, slack)
            return
        hit = self.scene.pick(*self.flat(px, py), slack)
        t = self.w.things.get(hit)
        twice = self.last_tap[1] == hit and hit is not None and self.t - self.last_tap[0] < 0.35
        self.last_tap = (self.t, hit)
        add = self.ctl.down("shift_l", "shift_r")
        if twice and t is not None and t.owner == self.me and t.spec["unit"]:
            self.choose(self.on_screen(t.kind), add)
            return
        if not fine and [
                u for u in self.mine() if u.spec["unit"]
        ] and (t is None or t.owner != self.me or
               (t.built < 1 or t.spec["taps"] or t.hp < t.spec["hp"]) and not t.spec["unit"] and self._builder()):
            self.order_at(px, py, slack)  # a finger's tap gives the order, too
            return
        if t is not None:
            self.choose([hit], add)
        elif not add:
            if hit in self.w.nodes:
                k = self.w.nodes[hit]
                self.say(f"{'Gas' if k.kind == 'vent' else 'Rich ore' if k.rich else 'Ore'}: {k.amount} left")
            self.chosen = []
            self.building = False

    # ------------------------------------------------------------------------------------------- keys

    def keys(self, dt):
        ctl = self.ctl
        busy = imgui.get_io().want_capture_mouse if self.frame else False
        k = self.zoom * dt * 0.95
        self.cam[0] += (("right" in ctl.held) - ("left" in ctl.held)) * k
        self.cam[1] += (("down" in ctl.held) - ("up" in ctl.held)) * k * 0.8
        z = (ctl.down("minus", "kp_subtract", "next")) - (ctl.down("equal", "plus", "kp_add", "prior"))
        if z:
            self._zoom(1 + z * dt * 1.2)
        if ctl.wheel and not busy:
            self._zoom(1.13**-ctl.wheel, ctl.pointer)
        if ctl.down(2) and self.frame:  # the middle button drags the field
            x, y = ctl.pointer
            if self.held is not None:
                a, d = self.spread()
                self.cam[0] -= (x - self.held[0]) / self.frame.width * a
                self.cam[1] -= (y - self.held[1]) / self.frame.height * d
            self.held = (x, y)
        else:
            self.held = None
        self._bound()
        if ctl.tap(3) and not busy and self.frame:
            if self.arm is not None:
                self.arm = self.put = None
            elif self.mine():
                self.order_at(*ctl.pointer)
        if self.resting is not None and self.resting[0] in self.fingers and self.t - self.resting[1] > HOLD and \
                self.box is None and self.arm is None and len(self.fingers) == 1 and not ctl.mouse:
            f = self.fingers[self.resting[0]]  # it's rested there: now it draws a box
            self.box, self.resting = [f.start_x, f.start_y, f.x, f.y], None
            rumble.pulse(0.04, 0.3, 0.3)
        card = None
        control = ctl.down("control_l", "control_r")
        for key in list(ctl.tapped):
            n = int(key) if key.isdigit() and key != "0" else SHIFTED.get(key, 0)
            if n:
                self.group(n, "set" if control else "add" if key in SHIFTED else "")
            elif key in KEYS and len(key) == 1 and not control:
                card = card or self.card()
                self.press(card[KEYS.index(key)])
            elif key == "f1" or key == "tab":
                self.next_idler()
            elif key == "f2":
                self.choose(self.army())
            elif key == "space":
                if self.alarm is not None:
                    self.go(*self.alarm)
            elif key == "h" or key == "home":
                home = next((t for t in self.w.of(self.me) if t.spec.get("home")), None)
                if home is not None:
                    self.choose([home.id])
                    self.go(home.x, home.y)
            elif key == "delete" and self.mine() and not self.mine()[0].spec["unit"]:
                self._salvage(self.mine())

    held = None

    def group(self, n, how=""):
        """A numbered group: chosen, set to what's chosen, or added to."""
        got = [i for i in self.groups.get(n, []) if i in self.w.things]
        if how == "set":
            self.groups[n] = [t.id for t in self.mine()]
            self.say(f"Group {n}")
        elif how == "add":
            self.groups[n] = got + [t.id for t in self.mine() if t.id not in got]
            self.say(f"Group {n}")
        elif got:
            if sorted(got) == sorted(self.chosen):  # again: go and see them
                us = self.things()
                self.go(sum(t.x for t in us) / len(us), sum(t.y for t in us) / len(us))
            self.choose(got)

    def next_idler(self):
        idle = self.idlers()
        if not idle:
            self.say("Nobody's idle")
            return
        k = idle.index(self.chosen[0]) + 1 if len(self.chosen) == 1 and self.chosen[0] in idle else 0
        t = self.w.things[idle[k % len(idle)]]
        self.choose([t.id])
        self.go(t.x, t.y)

    # ------------------------------------------------------------------------------------------- each frame

    def play(self, dt, going=True):
        """A frame of play: the player's hands, and the battle going on. going: False while it's paused."""
        self.t += dt
        self.note_t -= dt
        self.chosen = [i for i in self.chosen if i in self.w.things and self.scene.sees(self.w.things[i])]
        if going:
            self.keys(dt)
            self.turn(dt)
        for p in self.flashes:
            p[2] += dt
        self.flashes = [p for p in self.flashes if p[2] < 2.5]
        self.danger = max(0.0, self.danger - dt * 0.12)
        self.scene.step(dt if going else 0.0)
        if self.sound is not None:
            self.sound.step(dt, self.danger)

    def turn(self, dt):
        """Time passes on the field."""
        self.acc = min(self.acc + dt * self.speed, 6 * DT)
        while self.acc >= DT:
            self.acc -= DT
            self.one()

    def one(self):
        """One step of the battle, and what came of it."""
        w = self.w
        w.step()
        self.scene.look()
        for e in w.pop_events():
            self.heard(e)

    def heard(self, e):
        """Something that happened."""
        w, what = self.w, e[0]
        self.scene.heard(e)
        if self.sound is not None:
            self.sound.heard(e, self.eye)
        if what == "shot":
            t = w.things.get(e[2])
            u = w.things.get(e[1])
            if t is not None and u is not None and self.me in (t.owner, u.owner):
                self.danger = min(1.0, self.danger + 0.03)
        elif what == "struck" and e[1] == self.me:
            t = w.things.get(e[2])
            self.flashes.append([e[3], e[4], 0.0, (1.0, 0.3, 0.25)])
            self.alarm, self.alarm_t = (e[3], e[4]), self.t
            a, d = self.spread()
            fx, fy = self.scene.ground.flat(e[3], e[4])
            away = abs(fx - self.cam[0]) > a / 2 or abs(fy - self.cam[1]) > d / 2
            if away and self.t - self.struck > 9 and self.sound is not None:
                self.struck = self.t
                self.sound.tell("hurt" if t is None or t.spec["unit"] and not t.spec.get("worker") else "base")
        elif what == "no" and e[1] == self.me:
            self.no(e[2])
        elif what == "out" and e[1] != self.me and not w.over:
            self.say(f"{w.sides[e[1]].name} is out of it", 4)
        elif what == "over":
            self.arm, self.building, self.box = None, False, None
            self.scene.look()
        self.happened(e)

    def happened(self, e):
        """For the game that has this view: every event of the battle."""

    def draw_world(self, f, dt):
        self.frame = f
        w, sc = self.w, self.scene
        ctl = self.ctl
        fine = ctl.mouse or ctl.pads.active
        ghost, rings, lines = None, list(self.marks), []
        hover = None
        busy = imgui.get_io().want_capture_mouse
        if self.arm is not None and self.arm[0] == "build":
            kind = self.arm[1]
            at = self._spot(kind, *self.place(*ctl.pointer)) if fine and not busy else self.put
            if at is None and not fine:
                at = self.put = self._spot(kind, *self.place(f.width / 2, f.height * 0.42))
            if at is not None:
                spec = BUILDINGS[kind]
                bx, by = w.spot(kind, *at)
                why = w.cant_build(self.me, kind, *at, pay=False, builder=self._builder())
                ghost = (kind, bx, by, {(x, y): not why for x in range(bx, bx + spec["w"])
                                        for y in range(by, by + spec["h"])})
                self.tip = dict(title=spec["title"], about=why or
                                ("" if fine else "Tap it once more to build it there."), cost=None, off=why)
                if spec["weapon"]:
                    rings.append(
                        (bx + spec["w"] / 2, by + spec["h"] / 2, spec["weapon"]["range"] + spec["size"], (1, 0.5, 0.4)))
                if self.side.people == "lattice":
                    rings += [(t.x, t.y, t.spec["link"], (0.4, 0.9, 1.0)) for t in w.of(self.me)
                              if t.kind in ("core", "beacon") and t.built >= 1]
        elif fine and not busy:
            hover = sc.pick(*self.flat(*ctl.pointer))
        for t in self.mine()[:24]:
            if not t.spec["unit"]:
                if t.rally:
                    r = t.rally
                    to = (r[1], r[2])
                    if r[0] == "on":
                        n = w.nodes.get(r[1]) or w.things.get(r[1])
                        to = None if n is None else n.centre if hasattr(n, "centre") else (n.x, n.y)
                    if to:
                        lines.append((t.x, t.y, *to, (0.9, 0.9, 0.4)))
                if t.spec["weapon"]:
                    rings.append((t.x, t.y, t.spec["weapon"]["range"] + t.spec["size"], (1, 0.5, 0.4)))
            elif self.together():  # the way they've been told to go
                x, y = t.x, t.y
                for o in t.orders:
                    if o[0] in ("move", "attack", "patrol") or o[0] == "build":
                        a, b = (o[1], o[2]) if o[0] != "build" else (o[2], o[3])
                        lines.append((x, y, a, b, war_scene.FOE if o[0] == "attack" else war_scene.MINE))
                        x, y = a, b
        sc.draw(f, self.eye,
                min(1.0, self.acc / DT) if not w.over else 1.0, set(self.chosen), hover, ghost, dt, lines, rings)

    # ------------------------------------------------------------------------------------------- the panels

    def _open(self, name, x, y, w, h, back=0.82):
        imgui.set_next_window_pos((x, y), imgui.Cond_.always)
        imgui.set_next_window_size((w, h))
        imgui.push_style_var(imgui.StyleVar_.window_padding, (0, 0))
        imgui.push_style_color(imgui.Col_.window_bg, (*PANEL, back))
        imgui.begin(
            f"###{name}", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
            | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_nav
            | imgui.WindowFlags_.no_bring_to_front_on_focus)
        imgui.pop_style_color()
        imgui.pop_style_var()
        return imgui.get_window_draw_list()

    def _button(self, dl, name, icon, x, y, b, key="", off=False, lit=False, n=0, part=None):
        """A square button with a picture on it: whether it's been pressed. Sets self.over if the pointer's on it."""
        imgui.set_cursor_screen_pos((x, y))
        hit = imgui.invisible_button(name, (b, b))
        held, self.over = imgui.is_item_active(), imgui.is_item_hovered() or imgui.is_item_active()
        tex, a, c = self.scene.icon(icon)
        dl.add_image(tex, (x + 1, y + 1), (x + b - 1, y + b - 1), a, c)
        col = imgui.color_u32
        if off:
            dl.add_rect_filled((x + 1, y + 1), (x + b - 1, y + b - 1), col(0.02, 0.03, 0.05, 0.62))
        if part is not None:
            dl.add_rect_filled((x + 1, y + b - 1 - (b - 2) * part), (x + b - 1, y + b - 1), col(0.4, 0.8, 1.0, 0.25))
        edge = (0.3, 0.42, 0.55, 0.8)
        if lit:
            edge = (0.5, 1.0, 0.6, 1.0)
        elif held:
            edge = (0.95, 0.95, 1.0, 1.0)
        elif self.over and self.ctl.mouse:
            edge = (0.55, 0.75, 0.95, 0.9)
        dl.add_rect((x, y), (x + b, y + b), col(*edge), 2.0, thickness=2.0 if lit else 1.0)
        small = max(10.0, b * 0.24)
        if key and self.ctl.mouse:
            hudkit.text(dl, (x + b * 0.07, y + b * 0.03), (225, 235, 245), key, small)
        if n:
            s = str(n)
            hudkit.text(
                dl, (x + b * 0.92 - imgui.calc_text_size(s)[0] * small * 1.15 / imgui.get_font_size(), y + b * 0.68),
                (255, 240, 170), s, small * 1.15)
        return hit

    def hud(self, f):
        """Everything over the field. Inside an ImGui frame."""
        self.frame = f
        s = self.ctl.pad.scale
        self.tip = self.tip if self.arm is not None and self.arm[0] == "build" else None
        b = max(34 * s, min(f.height * 0.115, 60 * s, f.width * 0.088))
        gap = max(2.0, 3 * s)
        if self.w.over:
            self._top(f, s)
            self._messages(f, s, 0)
            return
        tall = 3 * b + 4 * gap
        wide = 5 * b + 6 * gap
        self._map(f, tall, gap, b)
        self._card(f, wide, tall, b, gap)
        left, right = tall + 2 * gap, f.width - wide - 2 * gap
        self.narrow = right - left <= 5.5 * b
        if not self.narrow:  # between them, if there's room, or over the map
            w = min(right - left, 11 * b)
            self._chosen(f, (left + right - w) / 2, f.height - 2 * b - 3 * gap, w, 2 * b + 3 * gap, b, gap)
        else:
            self._chosen(f, gap, f.height - tall - 2 * b - 4 * gap - 0.8 * b, f.width - 2 * gap, 1.6 * b, b * 0.8, gap)
        self._top(f, s)
        self._messages(f, s, tall)
        self._hint(f, wide, tall, gap, s)
        if self.box is not None and math.hypot(self.box[2] - self.box[0], self.box[3] - self.box[1]) > 6 * s:
            dl = imgui.get_background_draw_list()
            a, c = (min(self.box[0], self.box[2]), min(self.box[1],
                                                       self.box[3])), (max(self.box[0],
                                                                           self.box[2]), max(self.box[1], self.box[3]))
            dl.add_rect_filled(a, c, imgui.color_u32(0.3, 1.0, 0.45, 0.10))
            dl.add_rect(a, c, imgui.color_u32(0.4, 1.0, 0.5, 0.9), thickness=1.5 * s)

    def _top(self, f, s):
        """What there is to spend, and the time."""
        side = self.side
        dl = imgui.get_background_draw_list()
        size = 17 * s
        x, y, h = f.width - 52 * s, 6 * s, 24 * s
        full = side.used >= side.cap and 0 < side.cap < 200
        used = f"{side.used}/{side.cap}" if side.cap else f"{side.used}"
        rows = (("supply", used, (255, 130, 110) if full else (235, 240, 245)),
                ("gas", f"{int(side.gas)}", (235, 240, 245)), ("ore", f"{int(side.ore)}", (235, 240, 245)))
        for icon, text, colour in rows:
            w = max(34 * s, imgui.calc_text_size(text)[0] * size / imgui.get_font_size())
            x -= w + h + 14 * s
            dl.add_rect_filled((x - 3 * s, y), (x + w + h + 8 * s, y + h), imgui.color_u32(*PANEL, 0.72), 4 * s)
            tex, a, c = self.scene.icon(icon)
            dl.add_image(tex, (x, y + 2 * s), (x + h - 4 * s, y + h - 2 * s), a, c)
            hudkit.text(dl, (x + h, y + (h - size) / 2), colour, text, size)
        hudkit.text(dl, (10 * s, 8 * s), (190, 205, 220), clock(self.w.time), 15 * s)
        y = 30 * s
        wrap = min(f.width * (0.24 if f.width > f.height else 0.42), 330 * s)  # (clear of the radio)
        for g in self.w.goals:
            done = g.get("done")
            colour = (130, 230, 140) if done else (240, 110, 95) if done is False else (240, 230, 190)
            mark = "Done: " if done else "Lost: " if done is False else "- "
            y = self._wrapped(dl, 10 * s, y, wrap, colour, mark + g["text"] + self._count(g), 14 * s) + 3 * s
        self.goals_y = y

    def _count(self, g):
        """How far a goal with a number to it has come."""
        n = g.get("count")
        if not n or g.get("done") is not None:
            return ""
        if g.get("gone"):
            return f" ({min(n, self.w.flags.get('gone:' + g['gone'], 0))} of {n})"
        if g.get("ore"):
            return f" ({min(n, int(self.side.tally['ore']))} of {n})"
        if g.get("until"):
            return f" ({clock(max(0, g['until'] - self.w.time))})"
        return ""

    def _wrapped(self, dl, x, y, wide, colour, text, size):
        """Text in lines no wider than that, down from y. Returns where the next would go."""
        k = size / imgui.get_font_size()
        line = ""
        for word in text.split():
            if line and imgui.calc_text_size(line + " " + word)[0] * k > wide:
                hudkit.text(dl, (x, y), colour, line, size)
                y, line = y + size * 1.2, "  " + word
            else:
                line = f"{line} {word}".strip() if line.strip() else word
        hudkit.text(dl, (x, y), colour, line, size)
        return y + size * 1.2

    def _messages(self, f, s, tall):
        if self.sound is not None:
            small = f.width < 700 * s  # (under the goals, if there's no room beside them)
            self.sound.draw(f, (f.width / 2, self.goals_y + 6 * s if small else 36 * s),
                            f.width * 0.94 if small else min(f.width * 0.52, 460 * s))
        if self.note_t > 0 and self.note:
            dl = imgui.get_background_draw_list()
            hudkit.text(dl, (f.width / 2, f.height - tall - 1.4 * imgui.get_font_size() - 60 * s), (255, 225, 160),
                        self.note, 17 * s, True, alpha=min(1.0, self.note_t * 2))

    def _map(self, f, size, gap, b):
        """The little map, with what helps fingers above it."""
        x, y = gap, f.height - size - gap
        dl = self._open("map", x, y, size, size)
        col = imgui.color_u32
        tex = self.scene.map(f.dt)
        dl.add_image(tex, (x + 2, y + 2), (x + size - 2, y + size - 2), (0, 0), (1, 1))
        w, n = self.w, self.w.n
        k = (size - 4) / n
        for node in w.nodes.values():
            cx, cy = node.centre
            if w.known(self.me, cx, cy):
                c = col(0.4, 1.0, 0.5, 0.9) if node.kind == "vent" else col(0.45, 0.85, 1.0, 0.9)
                dl.add_rect_filled((x + 2 + node.x * k, y + 2 + node.y * k),
                                   (x + 2 + (node.x + node.w) * k, y + 2 + (node.y + node.h) * k), c)
        colours = [col(*self.scene.colour(i)) for i in range(len(w.sides))]
        for kind, tx, ty, owner in w.recall[self.side.team].values():
            r = BUILDINGS[kind]["w"] / 2
            dl.add_rect_filled((x + 2 + (tx - r) * k, y + 2 + (ty - r) * k),
                               (x + 2 + (tx + r) * k, y + 2 + (ty + r) * k), colours[owner])
        for t in w.things.values():
            if t.inside or not self.scene.sees(t):
                continue
            r = max(1.0, 0.75 * k) if t.spec["unit"] else t.spec["w"] / 2 * k
            px, py = x + 2 + t.x * k, y + 2 + t.y * k
            c = col(1, 1, 1, 1) if t.id in self.chosen else colours[t.owner]
            dl.add_rect_filled((px - r, py - r), (px + r, py + r), c)
        for px, py, t, c in self.flashes:
            r = (3 + 9 * (t * 1.6 % 1.0)) * self.ctl.pad.scale
            dl.add_circle((x + 2 + px * k, y + 2 + py * k), r, col(*c, 1 - t / 2.5), 0, 2.0)
        a, d = self.spread()
        corner = [(self.cam[0] + p * a / 2, (self.cam[1] + q * d / 2) / SIN + 0.7) for p, q in ((-1, -1), (1, 1))]
        p0, p1 = [(x + 2 + min(n, max(0, cx)) * k, y + 2 + min(n, max(0, cy)) * k) for cx, cy in corner]
        dl.add_rect(p0, p1, col(1, 1, 1, 0.85), thickness=1.5)
        dl.add_rect((x, y), (x + size, y + size), col(*[v / 255 for v in EDGE], 0.9), thickness=1.5)
        imgui.set_cursor_screen_pos((x, y))
        pressed = imgui.invisible_button("field", (size, size))
        mx, my = imgui.get_mouse_pos()
        at = min(n - 1.0, max(1.0, (mx - x - 2) / k)), min(n - 1.0, max(1.0, (my - y - 2) / k))
        if self.arm is not None and self.arm[0] in ("move", "attack", "patrol", "rally", "gather"):
            if pressed:
                self._from_map(at)
        elif imgui.is_item_active():
            self.go(*at)
        if imgui.is_item_hovered() and self.ctl.tap(3) and self.mine():
            self.order_on(None, *at)
        imgui.end()

        # above it: idle hands, the army, the box and one after another; then the groups
        idle, r = len(self.idlers()), b * 0.86
        items = [("idle", idle, "Idle hands", self.next_idler, False),
                 ("army", 0, "The whole army", lambda: self.choose(self.army()), False)]
        if not self.ctl.mouse:
            items += [("box", 0, "Draw a box", lambda: setattr(self, "boxing", not self.boxing), self.boxing),
                      ("queue", 0, "One after another", lambda: setattr(self, "queueing", not self.queueing),
                       self.queueing)]
        if not idle:
            items = items[1:]
        y -= r + 2 * gap
        dl = self._open("helps", x, y, len(items) * (r + gap) + gap, r + gap, 0.0)
        for i, (icon, count, title, act, lit) in enumerate(items):
            if self._button(dl, icon, icon, x + gap / 2 + i * (r + gap), y + gap / 2, r, "", False, lit, count):
                act()
            if self.over and self.tip is None:
                self.tip = dict(title=title, about="", cost=None, off="")
        imgui.end()
        self._groups(f, x, y - (1.6 * b + 2 * gap if self.narrow and self.things() else 0), r * 0.7, gap)

    def _from_map(self, at):
        what = self.arm[0]
        if not self.together():
            self.arm = None
        if what in ("rally", "gather"):
            self.order_on(None, *at)
        else:
            self.order([what, *at], answer="attack" if what == "attack" else "move")

    def _groups(self, f, x, y, r, gap):
        """Numbered groups: tap to choose, hold to set."""
        have = {n: [i for i in ids if i in self.w.things] for n, ids in self.groups.items()}
        have = {n: ids for n, ids in have.items() if ids}
        shown = sorted(have)
        if not self.ctl.mouse and len(shown) < 4 and [t for t in self.mine() if t.spec["unit"]]:
            shown += [next(n for n in range(1, 10) if n not in shown)]  # an empty one, to set
        if not shown:
            return
        tall = len(shown) * (r + gap) + gap
        dl = self._open("groups", x, y - tall - gap, r * 1.5 + gap, tall, 0.0)
        for i, n in enumerate(shown):
            a, c = x + gap / 2, y - tall - gap / 2 + i * (r + gap)
            imgui.set_cursor_screen_pos((a, c))
            hit = imgui.invisible_button(f"group{n}", (r * 1.5, r))
            if imgui.is_item_activated():
                self.pressed = self.t
            down = imgui.is_item_active()
            if down and self.t - self.pressed > 0.5 and self.pressed > 0:
                self.group(n, "set")
                rumble.pulse(0.05, 0.3, 0.3)
                self.pressed = -1.0
            elif hit and self.pressed >= 0:
                self.group(n, "" if n in have else "set")
            on = n in have and sorted(have[n]) == sorted(self.chosen)
            dl.add_rect_filled((a, c), (a + r * 1.5, c + r), imgui.color_u32(*PANEL, 0.8), 3)
            dl.add_rect((a, c), (a + r * 1.5, c + r),
                        imgui.color_u32(0.5, 1.0, 0.6, 1.0) if on else imgui.color_u32(0.35, 0.48, 0.62, 0.9), 3)
            hudkit.text(dl, (a + r * 0.25, c + r * 0.14), (235, 240, 245), str(n), r * 0.6)
            hudkit.text(dl, (a + r * 0.85, c + r * 0.26), (170, 200, 220),
                        str(len(have[n])) if n in have else "+", r * 0.48)
        imgui.end()

    pressed = -1.0
    over = narrow = False
    goals_y = 0.0

    def _card(self, f, wide, tall, b, gap):
        slots = self.card()
        if not any(slots):
            return
        x, y = f.width - wide - gap, f.height - tall - gap
        first = next(i for i, v in enumerate(slots) if v) // 5
        if not self.ctl.mouse and self.arm is None:  # (no empty rows over the field on a small screen)
            y += first * (b + gap)
            tall -= first * (b + gap)
        else:
            first = 0
        dl = self._open("card", x, y, wide, tall)
        for i, v in enumerate(slots):
            if v is None or i // 5 < first:
                continue
            a, c = x + gap + i % 5 * (b + gap), y + gap + (i // 5 - first) * (b + gap)
            if self._button(dl, f"card{i}", v["icon"], a, c, b, KEYS[i].upper(), bool(v["off"]), v["lit"], v["n"]):
                self.press(v)
            if self.over:
                self.tip = v
        dl.add_rect((x, y), (x + wide, y + tall), imgui.color_u32(*[v / 255 for v in EDGE], 0.9), thickness=1.5)
        imgui.end()

    def _hint(self, f, wide, tall, gap, s):
        """What a button does, over the card."""
        t = self.tip
        if t is None and self.arm is not None:
            words = {
                "move": "Where to?", "attack": "Attack what, or where?", "patrol": "Between here and where?",
                "rally": "Meet where?", "gather": "Which ore, or whose gas?", "mend": "Mend what?",
                "out": "Which beacon?"
            }
            title = words.get(self.arm[0]) or TRICKS[self.arm[1]]["title"] + (": where?" if TRICKS[self.arm[1]]["on"]
                                                                              == "ground" else ": on whom?")
            t = dict(title=title, about="", cost=None, off="")
        if t is None:
            return
        w = min(max(wide, 250 * s), f.width - 2 * gap)
        imgui.set_next_window_pos((f.width - gap, f.height - tall - 2 * gap), imgui.Cond_.always, (1.0, 1.0))
        imgui.set_next_window_size((w, 0))
        imgui.set_next_window_bg_alpha(0.88)
        imgui.begin(
            "###hint", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_inputs
            | imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_saved_settings
            | imgui.WindowFlags_.no_nav | imgui.WindowFlags_.no_focus_on_appearing)
        imgui.text_colored((1.0, 0.93, 0.7, 1.0), t["title"])
        if t["cost"]:
            ore, gas, supply = t["cost"]
            parts = [("ore", ore), ("gas", gas), ("supply", supply)]
            for name, v in parts:
                if v:
                    imgui.same_line()
                    short = name == "ore" and self.side.ore < v or name == "gas" and self.side.gas < v
                    imgui.text_colored((1.0, 0.5, 0.4, 1.0) if short else (0.7, 0.9, 1.0, 1.0), f" {v:g} {name}")
        if t["about"] and t["about"] != t["off"]:
            imgui.text_wrapped(t["about"])
        if t["off"]:
            imgui.push_style_color(imgui.Col_.text, (1.0, 0.55, 0.45, 1.0))
            imgui.text_wrapped(t["off"])
            imgui.pop_style_color()
        imgui.end()

    def _chosen(self, f, x, y, w, h, b, gap):
        """Who's chosen: one in full, or everybody by kind."""
        us = self.things()
        if not us:
            return
        dl = self._open("chosen", x, y, w, h)
        s = self.ctl.pad.scale
        kinds = {}
        for t in us:
            kinds.setdefault(t.kind, []).append(t)
        if len(us) == 1:
            self._one(dl, us[0], x, y, w, h, b, gap, s)
        else:
            order = sorted(kinds, key=lambda k: (KINDS[k].get("supply", 0), k), reverse=True)
            r = min(b, (w - gap) / max(1, len(order)) - gap)
            for i, k in enumerate(order):
                a = x + gap + i * (r + gap)
                hurt = sum(t.hp for t in kinds[k]) / sum(t.spec["hp"] for t in kinds[k])
                if self._button(dl, f"kind{k}", k, a, y + gap, r, n=len(kinds[k])):
                    self.choose([t.id for t in kinds[k]])
                if self.over and self.tip is None:
                    self.tip = dict(title=f"{len(kinds[k])} {KINDS[k]['title'].lower()}", about="Only these.",
                                    cost=None, off="")
                hudkit.bar(dl, (a + 2, y + gap + r + 4 * s, a + r - 2, y + gap + r + 9 * s), hurt,
                           colour=(90, 220, 100) if hurt > 0.6 else (235, 200, 70) if hurt > 0.3 else (230, 80, 60),
                           rounding=1)
            hudkit.text(dl, (x + gap * 2, y + h - 21 * s), (190, 205, 220), f"{len(us)} chosen", 14 * s)
        dl.add_rect((x, y), (x + w, y + h), imgui.color_u32(*[v / 255 for v in EDGE], 0.9), thickness=1.5)
        imgui.end()

    def _one(self, dl, t, x, y, w, h, b, gap, s):
        spec, mine = t.spec, t.owner == self.me
        r = min(h - 2 * gap, 1.55 * b)
        tex, a, c = self.scene.icon(t.kind)
        dl.add_image(tex, (x + gap, y + gap), (x + gap + r, y + gap + r), a, c)
        tx, size = x + r + 4 * gap, 14 * s
        hudkit.text(dl, (tx, y + gap), (245, 240, 215) if mine else (255, 170, 150), spec["title"], 17 * s)
        if not mine:
            hudkit.text(dl, (tx, y + gap + 21 * s), (190, 205, 220), self.w.sides[t.owner].name, size)
        line = f"{math.ceil(t.hp)}/{spec['hp']}"
        if spec["shield"]:
            line += f"  shield {math.ceil(t.shield)}/{spec['shield']}"
        if spec["energy"] and mine:
            line += f"  energy {int(t.energy)}"
        y2 = y + gap + (21 if mine else 40) * s
        hudkit.text(dl, (tx, y2), (150, 230, 155), line, size)
        gun = t.weapon or spec["weapon"]
        words = []
        if gun is not None:
            more = self.w.level_of(t.owner, "weapons") * max(1, int(gun["dmg"] / 10 + 0.5)) if spec["unit"] else 0
            words.append(f"{gun['title']} {gun['dmg'] + more}")
        if self.w.armour(t):
            words.append(f"armour {self.w.armour(t):g}")
        if t.kills:
            words.append(f"{t.kills} down")
        if not t.linked:
            words.append("No beacon near: half as fast")
        if words:
            hudkit.text(dl, (tx, y2 + 17 * s), (190, 205, 220), "  ".join(words), size)
        if t.built < 1:
            hudkit.bar(dl, (tx, y + h - 16 * s, x + w - 3 * gap, y + h - 8 * s), t.built, colour=(235, 235, 235),
                       rounding=2)
        elif t.queue and mine:  # what it's making: a tap takes one back
            q = b * 0.72
            for i, (what, part) in enumerate(t.queue):
                left = x + w - (len(t.queue) - i) * (q + gap) if self.narrow else tx + i * (q + gap)
                if self._button(dl, f"queue{i}", what, left, y + h - q - gap, q, part=part if i == 0 else None):
                    self.send(dict(do="undo", id=t.id, k=i))
                if self.over and self.tip is None:
                    title = (UNITS.get(what) or STUDIES[what])["title"]
                    self.tip = dict(title=title, about="Tap to take it back.", cost=None, off="")
