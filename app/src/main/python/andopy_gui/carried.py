"""What you carry from world to world: the hub's bag (andopy_gui.hub). Whatever's in your hands and holsters as you
leave its armoury goes through the portals with you, with the shots that are in it: only the armoury fills it again.

A game takes it in with a few lines. foes(): each one's (itself, its middle, its radius); solid(p): whether there's
something in the way at p.

    def shot(at, way, far, harm):                 # something of the player's flies: what's in the next far metres?
        d, foe = carried.first(at, way, far, solid, foes())
        if foe is not None:
            hurt(foe, harm)
        return d                                  # how far off it hit, or None

    arms = carried.Arms(view, shot, foe=20.0)     # foe: an ordinary foe's health there
    ...
    if not arms.step(dt, eye, ahead, firing):     # each frame. True: one of the bag's is in your hand, so what's
        ...                                       # fired is that, and not the game's own
    if not arms.draw(cam, f, lights):             # with the world, last. True: it's drawn, instead of the game's own
        hands.draw(r)

arms.away() puts it back in the bag, when the player picks one of the game's own. Charms work in games that ask for
them: damage * strength(), speed * pace(), hurt * soak().

The bag's window opens with F2, or from its button while a game's paused, in every game with andopy_gui.controls. All of
it does nothing unless the game was opened from the hub, so a game needn't ask.

What's in it is plain data, a dict each: "kind" ("weapon" or "charm"), "name", "from" (the world it's from), and "look"
(what to make its model with). A weapon has "shots" and "full" (None: it needs none), "harm" (1 is an ordinary foe's
whole health), "every" (seconds), "speed" (metres a second; 0: it's a blade), "reach" (metres) and "blast"; a charm
"gives" ("strength", "pace" or "toughness"), "by" and "left" (seconds). give() puts something in: a game's own things
too.
"""
import atexit
import json
import math
import os
import time

import numpy as np

from andopy_gui import gamepad, wayback

__all__ = ["Arms", "Bag", "active", "bag", "first", "give", "pace", "soak", "strength"]

GUNS = {  # the armoury's: shots, harm, seconds between, metres a second, reach, blast
    "rifle": (90, 0.22, 0.125, 75.0, 60.0, 0.0), "pistol": (40, 0.34, 0.22, 55.0, 45.0, 0.0),
    "knife": (None, 0.55, 0.45, 0.0, 1.9, 0.0), "grenade": (3, 1.8, 0.8, 13.0, 40.0, 4.0)
}
MAKERS = {"league": "League", "aumbrel": "Aumbrel", "grown": "Grown", "cut": "Cut crystal", "engine": "Engine",
          "patched": "Patched"}
GLOW = {"league": (0.35, 0.7, 1.0), "aumbrel": (0.3, 1.0, 0.95), "grown": (0.5, 1.0, 0.35), "cut": (0.8, 0.45, 1.0),
        "engine": (1.0, 0.3, 0.15), "patched": (1.0, 0.6, 0.2)}
CHARMS = {"strength": ("Charm of strength", 1.35, "you hit harder"),
          "pace": ("Charm of swiftness", 1.25, "you walk faster"),
          "toughness": ("Charm of toughness", 1.35, "you're hurt less")}
MINUTES = 10                                             # what a charm lasts, of play
MOST = 60                                                # as much as goes in
LONG = ("shoulder_right", "shoulder_left")
SMALL = ("hip_right", "hip_left", *LONG)
POUCHES = ("pouch_4", "pouch_3", "pouch_2", "pouch_1")
OURS = ("hub", "craft")                                  # the makers whose things are drawn here, in every game
KNIFE = (0.0, 0.03, 0.0), (0.0, 0.31, 0.0)               # where its blade is, in the hand's frame
FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])                   # from the way a hand points (-z) to a model's (+z)


def weapon(kind, style, shots=None):
    """One of the armoury's, as an item: full, unless it's said how many shots are in it."""
    full, harm, every, speed, reach, blast = GUNS[kind]
    name = {"grenade": f"{MAKERS[style]} grenades"}.get(kind, f"{MAKERS[style]} {kind}")
    return {"kind": "weapon", "name": name, "from": "The hub", "look": {"maker": "hub", "kind": kind, "style": style},
            "shots": full if shots is None or full is None else max(0, min(full, int(shots))), "full": full,
            "harm": harm, "every": every, "speed": speed, "reach": reach, "blast": blast, "long": kind == "rifle"}


def charm(gives, minutes=MINUTES, whence=""):
    """A charm, as an item."""
    name, by, _ = CHARMS[gives]
    return {"kind": "charm", "name": name, "from": whence, "gives": gives, "by": by, "left": minutes * 60.0,
            "on": False}


def _sound_item(d):
    """d, if it's something that can be used; else None. (The file may have been written by anybody.)"""
    def num(k, least, most):
        v = float(d[k])
        if not least <= v <= most:                       # (nor is a NaN)
            raise ValueError(k)
        return v
    try:
        out = {"kind": d["kind"], "name": str(d["name"])[:60], "from": str(d.get("from", ""))[:60]}
        if d["kind"] == "charm":
            if d["gives"] not in CHARMS:
                return None
            out.update(gives=d["gives"], by=num("by", 1.0, 3.0), left=num("left", 0.0, 36000.0), on=bool(d.get("on")))
        elif d["kind"] == "weapon":
            look = d["look"]
            if look["maker"] == "hub":
                if look["kind"] not in GUNS or look["style"] not in MAKERS:
                    return None
            elif look["maker"] == "craft":               # made in the hub's workshop (andopy_gui.pieces)
                look = {"maker": "craft", "name": str(look["name"])[:32],
                        "glow": [max(0.0, min(1.0, float(c))) for c in look["glow"]][:3]}
                if len(look["glow"]) != 3:
                    return None
            elif look["maker"] != "procgen" or not isinstance(look["asset"], str):
                return None
            full = None if d["full"] is None else int(num("full", 1, 9999))
            out.update(look=dict(look), full=full, shots=None if full is None else int(num("shots", 0, full)),
                       harm=num("harm", 0.0, 20.0), every=num("every", 0.02, 10.0), speed=num("speed", 0.0, 500.0),
                       reach=num("reach", 0.2, 500.0), blast=num("blast", 0.0, 30.0), long=bool(d.get("long")))
        else:
            return None
        return out
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def is_long(it):
    """Whether it goes over a shoulder, and not on a hip."""
    return bool(it.get("long"))


class Bag:
    """The player's: things, a list of items; out: which of them is in the hand, or None. (Nickels, the cube and toys
    are prizes.Shelf's, and only shown with it.)"""

    def __init__(self, path=None):
        self.path = path or os.path.join(os.path.dirname(gamepad._path()), "hub_bag.json")
        self.things, self.out, self.dirty = [], None, None
        self.read()

    def read(self):
        self.things, self.out, self.dirty = [], None, None
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            rows = [_sound_item(q) for q in d["things"][:MOST]]
            out = d.get("out")
            if isinstance(out, int) and 0 <= out < len(rows):
                self.out = rows[out]
            self.things = [q for q in rows if q is not None]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                         # (there's none yet, or it's not ours)
        return self

    def keep(self):
        """Writes it. Whether that could be done."""
        self.dirty = None
        n = next((i for i, q in enumerate(self.things) if q is self.out), None)
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                json.dump({"things": self.things, "out": n}, f)
            os.replace(self.path + ".new", self.path)
            return True
        except OSError:
            return False

    def later(self):
        """It's to be written before long: shots change often."""
        if self.dirty is None:
            self.dirty = time.perf_counter()

    weapons = property(lambda self: [q for q in self.things if q["kind"] == "weapon"])
    charms = property(lambda self: [q for q in self.things if q["kind"] == "charm"])

    def take_out(self, item):
        """item in the hand, or None: all of it in its place."""
        self.out = item
        self.later()

    def spend(self, item):
        """One shot of it. Whether there was one."""
        if item["shots"] is None:
            return True
        if item["shots"] < 1:
            return False
        item["shots"] -= 1
        self.later()
        return True


_bag, _arms = None, None                                 # the player's; and the newest game's Arms, if it has one
showing = False                                          # whether the bag's window is open
here = False                                             # (the hub itself says so: its bag's the same)
_known = False                                           # whether the game has andopy_gui.controls
_asked = set()                                           # the charms this game has asked after
_note, _noted = "", -99.0                                # what's said for a while, and since when


def active():
    """Whether there's a bag at all: in the hub, and in what's opened from it."""
    return here or wayback.from_hub()


def bag():
    """The player's own."""
    global _bag
    if _bag is None:
        _bag = Bag()
    return _bag


def give(item):
    """Puts something in the bag: whether it's in. (Not without the hub, nor in a full one.)"""
    item = _sound_item(item) if active() else None
    b = bag() if item is not None else None
    if b is None or len(b.things) >= MOST:
        return False
    b.things.append(item)
    return b.keep()


def earned(title):
    """An achievement was reached, in a game that was opened from the hub: a charm comes of it."""
    if here or not active():
        return
    kinds = sorted(CHARMS)
    it = charm(kinds[sum(map(ord, title)) % len(kinds)], whence=title)
    if give(it):
        say(f"{it['name']}: it's in your bag")


def _by(gives):
    _asked.add(gives)
    if not active():
        return 1.0
    return max((q["by"] for q in bag().charms if q["on"] and q["gives"] == gives), default=1.0)


def strength():
    """What the player's own damage is times, by the charms they've put on: 1 or more."""
    return _by("strength")


def pace():
    """And how fast they walk."""
    return _by("pace")


def soak():
    """And what hurts them: 1 or less."""
    return 1.0 / _by("toughness")


def say(text):
    global _note, _noted
    _note, _noted = text, time.perf_counter()


def first(at, way, far, solid=None, foes=(), step=0.12):
    """What's first along a line: (how far off, the foe or None), or (None, None). See the module's doc; way is a
    unit vector."""
    at, way = np.asarray(at, float), np.asarray(way, float)
    best = None, None
    for foe, middle, radius in foes:
        to = np.asarray(middle, float) - at
        along = float(to @ way)
        near = float(to @ to) - along * along
        if near < radius * radius:
            d = max(0.0, along - math.sqrt(radius * radius - near))
            if along > -radius and d <= far and (best[0] is None or d < best[0]):
                best = d, foe
    if solid is not None:
        end, d = far if best[0] is None else best[0], 0.0
        while d < end:
            d = min(end, d + step)
            if solid(at + way * d):
                return d, None
    return best


# ------------------------------------------------------------------ in a game

class Arms:
    """The bag's weapons in a game: see the module's doc. shot(at, way, far, harm): how far off it hit, or None. foe:
    how much health an ordinary foe has there. burst(at, reach, harm): something went off there (without it, what's hit
    is all that a grenade hurts)."""

    def __init__(self, view, shot, foe=10.0, burst=None):
        self.view, self.shot, self.foe, self.burst = view, shot, float(foe), burst
        self.bolts, self.flashes = [], []                # [place, speed, metres left, item, how far beside that it's
        #                                                  seen: it comes out of the muzzle]; [place, colour, age, size]
        self.wait, self.kick, self.side, self._was = 0.0, 0.0, 1, True
        self._at, self._eye, self._to = None, None, None # where it was drawn: +z ahead; and the way you looked
        self._used = -1.0
        self.up = np.array((0.0, 1.0, 0.0))              # which way that is, where it's not +y
        self.apart = None                                # where it is (4x4), if they see themselves from outside
        self.idle = False                                # whether the player's hands are busy with something else

    @property
    def out(self):
        """The weapon in the hand, or None."""
        return bag().out if active() and not self.idle else None

    def moved(self, m):
        """The game's places aren't where they were: m, a 4x4 matrix, takes the old ones to the new."""
        turn = m[:3, :3]
        for q in self.bolts:
            q[0], q[1], q[4] = turn @ q[0] + m[:3, 3], turn @ q[1], turn @ q[4]
        for q in self.flashes:
            q[0] = turn @ q[0] + m[:3, 3]

    def away(self):
        """It's back in its place: the player's picked something of the game's own."""
        if self.out is not None and time.perf_counter() - self._used < 1.0:  # (not as a game gives them their first)
            bag().take_out(None)

    def step(self, dt, eye, ahead, firing):
        """dt seconds more. eye, ahead: where the player looks from, and which way; firing: whether the trigger's held.
        Whether one of these is in the hand: the trigger's its own, then."""
        global _arms
        if not active():
            return False
        _arms, self._used = self, time.perf_counter()
        self._eye, self._to = np.asarray(eye, float), np.asarray(ahead, float)
        self._belt()
        self.wait, self.kick = self.wait - dt, max(0.0, self.kick - dt * 6.0)
        self._fly(dt)
        for q in self.flashes:
            q[2] += dt
        self.flashes = [q for q in self.flashes if q[2] < 0.16 * q[3]]
        pressed, self._was = firing and not self._was, bool(firing)
        it = self.out
        if it is None:
            return False
        if it["speed"] <= 0:
            self._swing(it)
        if self.wait <= 0 and (pressed or firing and it["every"] < 0.2):
            self.fire(it)
        return True

    def _swing(self, it):
        """In a headset a knife cuts what it goes through."""
        from andopy_gui import blows
        b = blows.of(self.view)
        if b is None:
            return
        b.hold(None, 0.3, 1.0 / it["every"], KNIFE)
        if not b.on or self._at is None or self.wait > 0 or b.fast < blows.LEAST:
            return
        m = self._at
        way = m[:3, 1] / np.linalg.norm(m[:3, 1])
        if self.shot((m @ (0, 0.02, 0, 1))[:3], way, 0.45, it["harm"] * self.foe * strength() *
                     min(blows.MOST, b.fast / blows.FULL)) is not None:
            self.wait = it["every"]
            b.lands()
            _play("sword_hit", 0.6)

    def _aim(self):
        """(where a shot begins, which way it goes)."""
        if self._at is not None and self._in_hand():     # (in a headset it's what the hand points at)
            m = self._at
            return (m @ (0, 0.038, 0.12, 1))[:3], m[:3, 2] / np.linalg.norm(m[:3, 2])
        way = self._to / max(1e-6, float(np.linalg.norm(self._to)))
        return self._eye, way

    def _in_hand(self):
        from andopy_gui import vr
        s = vr.stage(self.view)
        return s is not None and s.world.on and s.world.armed is not None

    def fire(self, it):
        """One shot, or one blow. Whether there was."""
        from andopy_gui import rumble
        self.wait = it["every"]
        if not bag().spend(it):
            _play("ui_click", 0.5, 0.7)
            say("Empty. The hub's armoury fills it")
            return False
        at, way = self._aim()
        self.kick = 1.0
        harm = it["harm"] * self.foe * strength()
        if it["speed"] <= 0:
            _play("sword_swing", 0.6)
            if self.shot(at, way, it["reach"], harm) is not None:
                _play("sword_hit", 0.6)
                rumble.play("strike")
            return True
        if it["blast"] > 0:
            self.throw(it, at, way * it["speed"] + 2.2 * self.up)
            return True
        self.bolts.append([np.array(at, float), way * it["speed"], it["reach"], it, self._beside(at, 0.62 if is_long(it)
                                                                                                  else 0.24)])
        _play("laser" if it["look"]["maker"] in OURS else "gunshot", 0.4, 1.0 if is_long(it) else 1.25)
        rumble.play("shot", 0.5)
        return True

    def throw(self, it, at, speed):
        _play("sword_swing", 0.4, 1.4)
        self.bolts.append([np.array(at, float), np.array(speed, float), it["reach"], it, self._beside(at, 0.1)])

    def _beside(self, at, far):
        """From where a shot begins to the muzzle that it's seen to come out of."""
        if self._at is None or self._in_hand():
            return np.zeros(3)
        return (self._at @ (0, 0.038, far, 1))[:3] - at

    def _fly(self, dt):
        going = []                                       # (never remove(): that would compare their places)
        for q in self.bolts:
            at, speed, left, it, _ = q
            far = float(np.linalg.norm(speed)) * dt
            if far <= 1e-6:
                going.append(q)
                continue
            way, blast = speed / np.linalg.norm(speed), it["blast"]
            harm = it["harm"] * self.foe * strength()
            hit = self.shot(at, way, far, harm * (0.25 if blast and self.burst is not None else 1.0))
            if hit is not None:
                on = at + way * hit
                self.flashes.append([on, glow_of(it), 0.0, 2.5 if blast else 1.0])
                if blast:
                    _play("small_explosion", 0.8)
                    if self.burst is not None:
                        self.burst(on - way * 0.1, blast, harm)
                continue
            q[0], q[2], q[4] = at + speed * dt, left - far, q[4] * max(0.0, 1.0 - far / 4.0)
            if blast:
                q[1] = speed - 9.8 * dt * self.up
            if q[2] > 0:
                going.append(q)
        self.bolts = going

    # ------------------------------------------------------------------ worn, in a headset
    def _belt(self):
        from andopy_gui import belt
        b = belt.of(self.view)
        if b is None:
            return
        mine = bag()
        for e in b.given:
            it = e[3].key if e[3] is not None else None
            if e[0] == "draw":
                mine.take_out(it)
                self.side = e[1]
                _play("ui_click", 0.4)
            elif e[0] == "holster":
                mine.take_out(None)
            elif e[0] == "throw" and mine.spend(it):
                self.throw(it, e[4], e[5])
        if any(e[0] in ("draw", "holster") for e in b.events):       # one of the game's own is in that hand now
            mine.take_out(None)
        lent = {}
        free, pouches = {p for p in SMALL if p not in b.own}, [p for p in POUCHES if p not in b.own]
        for it in mine.weapons:
            if it["blast"] and it["speed"] and it is not mine.out:
                if it["shots"] != 0 and pouches:
                    lent[pouches.pop(0)] = belt.Item(it, f"{it['name']}: {it['shots']}", "throw")
                continue
            at = next((p for p in (LONG if is_long(it) else SMALL) if p in free), None)
            if at is not None:
                free.discard(at)
                lent[at] = None if it is mine.out else belt.Item(it, it["name"], "gun")
        b.lend(**lent)

    # ------------------------------------------------------------------ how it looks
    def held(self, view):
        """Where the one in the hand is, seen through view: (a 4x4 matrix, whether it's only laid over the picture), or
        None. In a headset it's put in the hand."""
        from andopy_gui import scene
        it, through = self.out, scene.through
        if it is None:
            return None
        if self.apart is not None:
            return self.apart, False
        if through is not None and hasattr(through, "carry"):
            m = through.carry(self.side, swings=it["speed"] <= 0)
            if m is None:
                return None
            through.fits(np.eye(4), _along(0.34) if is_long(it) else None)
            return np.asarray(m, float) @ FLIP, False
        m = np.linalg.inv(np.asarray(view, float))       # by your side, pointing at the middle of what you see
        k = self.kick * self.kick
        p = m @ (0.17, -0.19 + 0.01 * k, -0.40 + 0.05 * k, 1.0)
        z = (m @ (0, 0, -14.0, 1))[:3] - p[:3]
        z /= np.linalg.norm(z)
        x = np.cross(m[:3, 1], z)
        x /= np.linalg.norm(x)
        held = np.eye(4)
        held[:3, :3], held[:3, 3] = np.stack([x, np.cross(z, x), z], 1), p[:3]
        if it["speed"] <= 0:                             # (a blade's swung)
            a = 1.3 * math.sin(math.pi * min(1.0, self.kick))
            held = held @ np.array([[1, 0, 0, 0], [0, math.cos(a), -math.sin(a), 0],
                                    [0, math.sin(a), math.cos(a), 0], [0, 0, 0, 1.0]])
        return held, True

    def draw(self, camera, frame, lights=None, fog=None, over=True):
        """All of it, over the world: as wayback.Way.draw has them. over: on a screen, the one in the hand goes in front
        of everything there is. Whether there's one of these in the hand (then the game's own isn't)."""
        if not active():
            return False
        from andopy_gui import belt
        it = self.out
        b = belt.of(self.view)
        worn = b.shown(True) if b is not None else []
        if it is None and not (self.bolts or self.flashes or worn):
            self._at = None
            return False
        if isinstance(camera, (tuple, list)):
            view, proj = camera
        else:
            view, proj = camera.view_matrix(), camera.projection_matrix(frame.aspect)
        art = getattr(self.view, "_carried", None)
        if art is None:
            art = self.view._carried = _Art()
        rows = [(i.key, m) for i, m, _ in worn]
        held, laid = self.held(view) or (None, False)
        over = over and laid
        if held is not None and not over:
            rows.append((it, held))
        self._at = held
        art.draw(view, proj, rows, self.bolts, self.flashes, lights, (it, held) if over else None, camera, frame, fog,
                 self.up)
        return it is not None


def _along(z):
    m = np.eye(4)
    m[:3, 3] = 0.0, 0.03, -z
    return m


def glow_of(it):
    return GLOW.get(it["look"].get("style")) or tuple(it["look"].get("glow") or (1.0, 0.8, 0.5))


def _play(name, volume=0.5, pitch=1.0):
    from andopy_gui import procgen
    try:
        procgen.play(name, volume, pitch)
    except Exception:  # noqa: BLE001  no sound is no reason to stop a game
        pass


_VS = """#version 300 es
precision highp float;
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 color;
uniform mat4 view, projection, model;
out vec3 v_nor, v_at;
out vec2 v_is;
out vec3 v_col;
void main() {
    vec4 p = view * model * vec4(position, 1.0);
    v_at = p.xyz;
    v_nor = mat3(view) * mat3(model) * normal;
    v_is = uv;
    v_col = color.rgb;
    gl_Position = projection * p;
}
"""
_FS = """#version 300 es
precision highp float;
in vec3 v_nor, v_at, v_col;
in vec2 v_is;                                            // how much it glows, and whether it's metal
uniform vec3 sky, sunlight, sun, up, colour;
uniform float plain;
uniform vec4 fog;
out vec4 frag;
void main() {
    vec3 n = normalize(v_nor), e = normalize(-v_at);
    if (dot(n, e) < 0.0) n = -n;
    vec3 r = reflect(-e, n);
    float over = 0.5 + 0.5 * dot(r, up);
    vec3 light = sky * (0.62 + 0.38 * dot(n, up)) + sunlight * max(0.0, dot(n, sun)) + 0.10 * max(0.0, dot(n, e));
    vec3 c = v_col * light * mix(1.0, 0.45 + 1.1 * over, v_is.y);
    c += (sky * smoothstep(0.35, 0.95, over) * 0.35 + sunlight * pow(max(0.0, dot(r, sun)), 40.0)) *
         mix(0.12, 0.7, v_is.y) * mix(vec3(1.0), v_col, v_is.y);
    c += v_col * v_is.x;
    c = pow(max(c, 0.0), vec3(1.0 / 2.0));
    c = mix(c, colour, plain);
    frag = vec4(mix(c, fog.rgb, fog.a), 1.0);
}
"""


class _Art:
    """What draws them, in anybody's scene."""

    def __init__(self):
        from andopy_gui import scene
        self.shader = scene.Shader(_VS, _FS)
        self.ball, self.models = scene.Mesh.sphere(1.0, 12, 8), {}

    def model(self, it):
        """The mesh of something of the armoury's, or another game's own model (a procgen.Static)."""
        look = it["look"]
        key = json.dumps(look, sort_keys=True)
        if key not in self.models:
            try:
                self.models[key] = _mesh(look) if look["maker"] in OURS else _static(look)
            except Exception:  # noqa: BLE001  what it's made with isn't there any more: there's nothing to see, then
                self.models[key] = None
        return self.models[key]

    def draw(self, view, proj, rows, bolts, flashes, lights, over, camera, frame, fog=None, high=(0, 1, 0)):
        from andopy_gui.gl import gles as g
        sun, sunlight, sky = (0.3, 0.9, 0.3), 0.0, 0.8 if lights is None else lights
        if hasattr(lights, "ambient"):
            sun, sunlight, sky = -np.asarray(lights.sun_dir, float), lights.sun, np.asarray(lights.ambient) * 1.2 + 0.12
        turn = np.asarray(view, float)[:3, :3]
        sun = turn @ (np.asarray(sun, float) / max(1e-6, float(np.linalg.norm(sun))))
        say_ = dict(view=np.asarray(view, np.float32), projection=np.asarray(proj, np.float32), sun=tuple(sun),
                    up=tuple(map(float, turn @ np.asarray(high, float))),
                    sky=tuple(map(float, np.broadcast_to(sky, 3))),
                    sunlight=tuple(map(float, np.broadcast_to(sunlight, 3))), fog=(0.0, 0.0, 0.0, 0.0),
                    colour=(1.0, 1.0, 1.0), plain=0.0)
        others = []
        with wayback.amid():
            s = self.shader.use()
            for k, v in say_.items():
                s.set(k, v)
            for it, m in rows:
                self._one(s, it, m, others)
            s.set("plain", 1.0)
            for at, speed, _, it, beside in bolts:
                at = at + beside
                if it["blast"]:
                    s.set("plain", 0.0)
                    self._one(s, it, _place(at), others)
                    s.set("plain", 1.0)
                    continue
                way = speed / max(1e-6, float(np.linalg.norm(speed)))
                x = np.cross(high, way)
                x = x / np.linalg.norm(x) if np.linalg.norm(x) > 1e-3 else np.array((1.0, 0.0, 0.0))
                m = _place(at)
                m[:3, :3] = np.stack([x, np.cross(way, x), way], 1) * (0.016, 0.016, 0.26)
                self._ball(s, m, tuple(0.35 + 0.65 * c for c in glow_of(it)))
            for at, colour, age, big in flashes:
                k = 0.05 * big * (1.0 + age * 20.0 / big) * (1.0 - age / 0.16 / big) + 0.002
                self._ball(s, _place(at) @ np.diag((k, k, k, 1.0)), tuple(0.4 + 0.6 * c for c in colour))
            s.set("plain", 0.0)
            if over is not None:                         # in front of all there is, so that no wall's in the way
                g.glClear(g.GL_DEPTH_BUFFER_BIT)
                self._one(s, *over, others)
        if others and not isinstance(camera, (tuple, list)):         # another game's own: by its own renderer
            from andopy_gui import procgen
            with wayback.amid():
                r = procgen.renderer()
                r.begin(camera, frame)
                for model, m in others:
                    model.draw(r, np.asarray(m, np.float32))
                r.end()

    def _one(self, s, it, m, others):
        mesh = self.model(it)
        if mesh is None:
            return
        if it["look"]["maker"] not in OURS:
            others.append((mesh, m))
            return
        s.set("model", np.asarray(m, np.float32))
        mesh.draw()

    def _ball(self, s, m, colour):
        s.set("colour", colour)
        s.set("model", np.asarray(m, np.float32))
        self.ball.draw()


def _place(at):
    m = np.eye(4)
    m[:3, 3] = at
    return m


def _mesh(look):
    from andopy_gui import scene
    from procibattle.hifi import rooms, surfaces
    if look["maker"] == "craft":
        from andopy_gui import pieces
        a = pieces.model(look["name"])
        if a is None:                                    # (it's been thrown out)
            return None
    else:
        a = rooms.tool(look["kind"], look["style"]).arrays()
    is_ = np.stack([a["mat"][:, 1], a["mat"][:, 0] == surfaces.INDEX["metal"]], 1).astype(np.float32)
    return scene.Mesh(a["pos"], a["nor"], is_, a["col"][:, :3], a["idx"].reshape(-1))


def _static(look):
    from andopy_gui import procgen
    return procgen.Static(procgen.build(look["asset"], look.get("variant"), int(look.get("seed", 0)),
                                        **dict(look.get("params") or {})))


# ------------------------------------------------------------------ the window (controls and imgui.Renderer call these)

def keys(tapped):
    """The keys that were pressed (controls.Controls.update)."""
    global showing, _known
    _known = True
    if not active():
        return
    if "f2" in tapped:
        showing = not showing
    if "f3" in tapped and not showing:
        swap()


def swap():
    """The next of the weapons in the hand; after the last, none."""
    b = bag()
    if _arms is None or not b.weapons:
        return
    n = next((i for i, q in enumerate(b.weapons) if q is b.out), -1) + 1
    b.take_out(b.weapons[n] if n < len(b.weapons) else None)
    _play("ui_click", 0.4)


def show(dt, playing):
    """What there is to see of the bag, over everything. (imgui.Renderer.render does this.)"""
    if not active():
        return
    b = bag()
    if playing:
        for q in b.charms:
            if q["on"]:
                q["left"] -= dt
                b.later()
                if q["left"] <= 0:
                    b.things = [t for t in b.things if t is not q]
                    say(f"{q['name']}: it's worn off")
    if b.dirty is not None and time.perf_counter() - b.dirty > 2.0:
        b.keep()
    if showing:
        _window()
    elif _known and not playing and not here:
        _button()
    _status(b)


def _status(b):
    """The weapon in the hand and what's in it; what's just been said."""
    from andopy_gui import imgui
    now, said = time.perf_counter(), ""
    if _arms is not None and b.out is not None and now - _arms._used < 0.5:
        said = b.out["name"] + (f"   {b.out['shots']} / {b.out['full']}" if b.out["full"] is not None else "")
    if now - _noted < 4.0:
        said = f"{_note}   " + (f"({said})" if said and not _note.startswith("Charm") else "")
    if not said or showing:
        return
    w, h = imgui.shown()
    em, dl = imgui.get_font_size(), imgui.get_foreground_draw_list()
    wide = imgui.calc_text_size(said)[0]
    x, y = (w - wide) / 2, h * 0.85 - em
    dl.add_rect_filled((x - em * 0.7, y - em * 0.3), (x + wide + em * 0.7, y + em * 1.3),
                       imgui.color_u32(0.02, 0.02, 0.05, 0.6), em * 0.4)
    dl.add_text((x, y), imgui.color_u32(1.0, 0.95, 0.86, 1.0), said)


def _button():
    global showing
    from andopy_gui import imgui, prizes
    if prizes.asking():
        return
    em = prizes._window("From the hub###bagbutton", 13, (0.015, 0.97), (0.0, 1.0))
    if imgui.button("Your bag (F2)", (-1, em * 2.2)):
        showing = True
    imgui.end()


def _window():
    """The bag itself."""
    global showing
    from andopy_gui import imgui, prizes
    b, shelf = bag(), prizes.shelf()
    em = prizes._window("Your bag###bag", 30, (0.5, 0.5), (0.5, 0.5))
    can = _arms is not None and time.perf_counter() - _arms._used < 600.0
    w, h = imgui.shown()
    if imgui.begin_child("things", (0, min(h * 0.62, em * 25)), True):
        imgui.text_disabled("Weapons")
        if not b.weapons:
            imgui.text_wrapped("None. The armoury is behind the mist, at the end of the hub's hall.")
        for i, q in enumerate(b.weapons):
            n = "" if q["full"] is None else f"   {q['shots']} / {q['full']}"
            mark = "in your hand: " if q is b.out and can else ""
            imgui.begin_disabled(not can)
            if imgui.button(f"{mark}{q['name']}{n}##w{i}", (-1, em * 2.0)):
                b.take_out(None if q is b.out else q)
            imgui.end_disabled()
        if b.weapons and here:
            imgui.text_wrapped("You have them on you. They go through the portals with you, with what's in them: only "
                               "the armoury fills them again.")
        elif b.weapons and not can:
            imgui.text_wrapped("They stay in the bag here: they're for worlds that you fight in on foot.")
        imgui.text_disabled("Charms")
        if not b.charms:
            imgui.text_wrapped("None. Each achievement in a world you go to from the hub earns you one.")
        for i, q in enumerate(b.charms):
            left = f"{int(q['left']) // 60}:{int(q['left']) % 60:02d}"
            works = q["gives"] in _asked
            imgui.begin_disabled(not works and not q["on"])
            if imgui.button(f"{'worn: ' if q['on'] else ''}{q['name']}   {left}##c{i}", (-1, em * 2.0)):
                q["on"] = not q["on"]
                b.later()
            imgui.end_disabled()
            imgui.text_wrapped(f"While it's worn, {CHARMS[q['gives']][2]}." + ("" if works or here else
                                                                              " It does nothing in this world."))
        imgui.text_disabled("Prizes")
        rows = [f"Nickels: {shelf.nickels}"] if shelf.nickels else []
        rows += [f"The rainbow cube: {shelf.cube} left"] if shelf.cube else []
        rows += [f"{k}: {n}" for k, n in sorted(shelf.toys.items()) if n]
        for t in rows or ["None. They're at the counter in the fun hall."]:
            imgui.text_wrapped(t)
    imgui.end_child()
    if imgui.button("Close", (-1, em * 2.2)) or imgui.is_key_pressed(imgui.Key.escape, False):
        showing = False
    imgui.end()
    if not showing and b.dirty is not None:
        b.keep()


@atexit.register
def _flush():
    if _bag is not None and _bag.dirty is not None:
        _bag.keep()
