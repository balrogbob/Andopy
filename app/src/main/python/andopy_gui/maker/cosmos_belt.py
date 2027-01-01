"""What's worn in the space game, in a headset (andopy_gui.belt), on your own feet where there's fighting: your guns in
holsters, a knife at the hip, and medkits and grenades on the belt. Voyage.kit is a Kit: without a headset it has the
gun in your hand, as ever, and grenades to throw with a key. A blade in your hand (the knife, or one from the hub) stops
shots that it's in the way of, and sends them back with a swing: procibattle.warding, andopy_gui.blows."""
import numpy as np

from andopy_gui import belt, blows, carried, rumble
from procibattle import outland as O
from procibattle.hifi.geo import place

KNIFE = place(pitch=115.0)                               # (it's drawn by its handle: its blade goes down)
BLADE = (0.0, 0.05, 0.0), (0.0, 0.225, 0.0)              # where it begins and ends, in the hand's frame
NEAR, OUT = 0.3, 0.15                                    # metres from it that a shot's met; and how far before you it is
RAISED, CAUGHT = 1.1, 0.3                                # metres: how near a pull of the trigger stops a shot; and the
# seconds after one that it's sent back
FAST, SLOW = 1.7, 0.9                                    # metres a second: a blow, and the end of one


class Kit:
    """One for a Voyage."""

    def __init__(self, game):
        self.game, self.belt = game, None
        self.hand = "gun"                                # what the right one has: "gun", "knife" or "" for nothing
        self.holsters, self.told = belt.Holsters(), False
        self.holsters.swap("hip_left", "knife")
        self.struck, self.pulled = False, False
        self.warding, self.raised = None, 9.0            # (whose shots it stops; seconds since the trigger was pulled)

    where = property(lambda self: self.holsters.where)

    @property
    def armed(self):
        """Whether it's a gun that's in your hand."""
        return self.has == "gun"

    @property
    def has(self):
        """What's in your hand of the game's own: nothing, while there's something of the hub's bag in it."""
        return "" if self.game.bag.out is not None else self.hand

    def _wanted(self):
        """The belt, if you're somewhere to wear one."""
        g = self.game
        if g.helm.stage is None or g.state != "play" or g.view != "eyes" or g.trip is not None or \
                g.mode not in ("foot", "raid"):
            return None
        L = g.land
        if g.mode == "foot" and (L is None or L.mech is not None or L.riding or L.mount is not None):
            return None
        return belt.of(g.gl)

    def step(self, dt):
        """Each frame, before the game reads its keys."""
        g = self.game
        b = self.belt = self._wanted()
        self._wards(dt)
        if b is None:
            self.hand = "gun"
            if g.state == "play" and (g.ctl.tap("x", "1", "2", "3", "4") or g.ctl.wheel):
                g.bag.away()
            return
        b.main = 1
        f = O.foot(g.u)
        for e in b.events:
            self._does(e, f)
        if self.has != "gun" and (g.ctl.tap("x", "1", "2", "3", "4") or g.ctl.wheel):
            self.hand = "gun"
            g.bag.away()
        if self.has == "knife":
            self._cuts(b)
        self._wear(b, f)
        if not self.told:
            self.told = True
            g.say("Your guns, a knife and your belt are on you: reach for one, and squeeze", 5.0)

    def _wear(self, b, f):
        """What's where: a thing goes back where it was, or where there's room."""
        out = "knife" if self.has == "knife" else f["gun"] if self.has == "gun" else None
        worn = dict.fromkeys(belt.Holsters.ORDER)
        for p, n in self.holsters.lay({n: n in ("pistol", "knife") for n in f["guns"] + ["knife"] if n != out}).items():
            worn[p] = belt.Item(n, n.capitalize(), "gun")
        if carried.active():                             # (what's from the hub hangs where nothing of the game's does)
            full = [p for p in belt.Holsters.ORDER if worn[p] is not None]
            if self.game.bag.out is not None and len(full) == 4:
                worn[full[-1]] = None
            order = belt.Holsters.ORDER
            likes = order if out in ("pistol", "knife") else order[2:] + order[:2]
            home = next((p for p in likes if worn[p] is None), None) if out else None
            worn = {p: i for p, i in worn.items() if i is not None or p == home}
        pack = self.game.u.you.pack
        for p, n, kind in (("pouch_1", "medkit", "use"), ("pouch_4", "grenade", "throw")):
            many = int(pack.get(n, 0))
            if many > 0 or not carried.active():
                worn[p] = belt.Item(n, f"{O.ITEMS[n][0]}: {many}", kind) if many > 0 else None
        b.wear(**worn)

    def _does(self, e, f):
        g, what, place_ = self.game, e[0], e[2]
        was = "knife" if self.has == "knife" else f["gun"] if self.has == "gun" else None
        if what == "holster":
            self.holsters.swap(place_, was)
            self.hand = ""
            g.sound("equip", 0.2, 0.9)
        elif what == "draw":
            n = e[3].key
            self.holsters.swap(place_, was)
            if n == "knife":
                self.hand, self.struck = "knife", True   # (drawing it isn't a blow)
            else:
                self.hand, f["gun"] = "gun", n
            g.sound("equip", 0.25, 1.4)
        elif what == "use":
            g.heal()
        elif what == "throw":
            at, vel = self._there(e[4]), self._along(e[5]) * 1.35       # (it's lighter than it feels)
            if g.mode == "foot":
                vel = vel + np.asarray(g.land.vel, float)
            self.throw(tuple(map(float, at)), tuple(map(float, vel)))

    def throw(self, at=None, vel=None):
        """A grenade on its way. Whether there was one."""
        g = self.game
        who = g.land if g.mode == "foot" else g.deck if g.mode == "raid" else None
        if who is None or not hasattr(who, "throw") or not who.throw(at, vel):
            g.say("No grenades", 1.2)
            g.sound("ui_error", 0.25)
            return False
        g.sound("equip", 0.3, 0.7)
        return True

    # ------------------------------------------------------------------ a blade in the way
    def _bladed(self):
        """Whether there's a blade in your hand."""
        out = self.game.bag.out
        return self.belt is not None and (self.has == "knife" or out is not None and out["speed"] <= 0)

    def _wards(self, dt):
        """Shots at you can be seen coming while there's something to stop them with."""
        g = self.game
        who = (g.land if g.mode == "foot" else g.deck if g.mode == "raid" else None) if self._bladed() else None
        if self.warding is not None and self.warding is not who:
            self.warding.ward = None
        self.warding = who
        if who is None:
            return
        who.ward = self._stops
        h = self.belt.stage.hands[1]
        self.raised = self.raised + dt if h.here and h.trigger > 0.6 else 0.0
        b = blows.of(g.gl)
        if b is not None and self.has == "knife":
            b.hold(None, 0.3, 2.0, BLADE)

    def _stops(self, was, now):
        """One went from was to now, in the rules' places: "parry", "block" or None."""
        g = self.game
        if self.belt is None:
            return None
        b, s, was, now = blows.of(g.gl), self.belt.stage, self._seen(was), self._seen(now)
        chest = (s.world.origin @ np.append(s.head.p - (0.0, 0.3, 0.0), 1.0))[:3]
        way = (now - was) / max(1e-9, float(np.linalg.norm(now - was)))
        if b is not None:                                # (it's held out: at your hip it's in nothing's way)
            at = b.middle if b.on else None
            return b.stops(was, now, NEAR) if at is not None and float((chest - at) @ way) > OUT else None
        if blows.wanted() or not self.raised:
            return None
        ahead = s.world.origin[:3, :3] @ s.head.R @ np.array([0.0, 0.0, -1.0])       # (they'd rather press a button)
        near = was + way * min(float(np.linalg.norm(now - was)), max(0.0, float((chest - was) @ way)))
        if float(way @ ahead) > -0.3 or np.linalg.norm(near - chest) > RAISED:
            return None
        s.hands[1].buzz(0.8, 0.08)
        return "parry" if self.raised < CAUGHT else "block"

    # ------------------------------------------------------------------ the picture's places, and the rules'
    def _along(self, v):
        """A way in the picture, in the axes of where you are."""
        g = self.game
        turn = g.climb.pic_turn() if g.mode == "foot" else g.stuff.seen[1][:3, :3] if g.stuff.seen is not None else \
            np.eye(3)
        return np.asarray(turn).T @ np.asarray(v, float)

    def _there(self, p):
        g = self.game
        if g.mode == "foot":
            on = g.pic.on
            return self._along(p) / (on[2] if on is not None else 1.0) + np.asarray(g.land.eye(), float)
        if g.stuff.seen is None:
            return np.asarray(g.deck.eye(), float)
        return (np.linalg.inv(g.stuff.seen[1]) @ np.append(np.asarray(p, float), 1.0))[:3]

    def _seen(self, p):
        """And a place of the rules', in the picture."""
        g = self.game
        if g.mode == "foot":
            on = g.pic.on
            return np.asarray(g.climb.pic_turn()) @ (np.asarray(p, float) - np.asarray(g.land.eye(), float)) * (
                on[2] if on is not None else 1.0)
        return (np.asarray(g.stuff.seen[1]) @ np.append(np.asarray(p, float), 1.0))[:3] if g.stuff.seen is not None \
            else np.asarray(p, float)

    def _cuts(self, b):
        """A swing of the knife, or a pull of its trigger, cuts whoever's in front of the blade: once each."""
        g, s = self.game, b.stage
        h = s.hands[1]
        if not h.here or h.busy:
            return
        world = s.world.origin
        blade = h.aim.R @ np.array([0.0, 0.14, 0.0])
        fast = float(np.linalg.norm(h.speed + np.cross(h.turning, blade)))
        pull, was = h.trigger > 0.6, self.pulled
        self.pulled = pull
        thrust = pull and not was
        if fast < SLOW:
            self.struck = False
        if not thrust and (self.struck or fast < FAST):
            return
        at = self._there((world @ np.append(h.grip.p, 1.0))[:3])
        who = g.land if g.mode == "foot" else g.deck
        ways = [-h.aim.R[:, 2], h.aim.R[:, 1]]           # (the way the fist goes, and the blade)
        if fast > SLOW:
            ways.append(h.speed / max(1e-6, float(np.linalg.norm(h.speed))))
        for way in ways:
            way = self._along(world[:3, :3] @ way)
            if who.stab(tuple(map(float, at)), tuple(map(float, way)), min(1.6, 0.8 + 0.2 * fast)) is not None:
                self.struck = True
                h.buzz(0.8, 0.06)
                rumble.pulse(0.06, 0.4)
                g.sound("hurt", 0.25, 0.9)
                return
        if thrust:
            g.sound("equip", 0.15, 1.8)

    # ------------------------------------------------------------------ to see
    def holds(self, side):
        """Whether a hand has something from the belt."""
        return self.belt is not None and self.belt.held[side] is not None

    def rows(self, pic):
        """[(a model, its matrix)] of what's worn, for the picture."""
        out = []
        for item, m, side in self.belt.shown() if self.belt is not None else ():
            n = item.key
            tool = n if n in ("pistol", "knife", "grenade", "medkit") else "rifle"
            t = pic.store.get(("tool", tool, "league"), 2.0)
            if t is None or "body" not in t.things:
                continue
            out.append((t.things["body"], m @ KNIFE if n == "knife" and side is None else m))
        return out

    def label(self):
        """What a hand's over, in words, or ""."""
        b = self.belt
        at = next((p for p in b.over if p is not None), None) if b is not None else None
        if at is None:
            return ""
        item = b.items.get(at)
        return item.says if item is not None else "Put it away"

    def flying(self, pic):
        """Grenades in a ship's rooms: [(a model, its matrix in them)]."""
        t = pic.store.get(("tool", "grenade", "league"), 2.0) if getattr(self.game.deck, "live", None) else None
        if t is None or "body" not in t.things:
            return []
        return [(t.things["body"], place(q[0]) @ place(pitch=q[2] * 500.0)) for q in self.game.deck.live]
