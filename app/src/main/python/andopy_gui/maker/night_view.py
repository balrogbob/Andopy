"""A sneaking game on the screen: what the stealth maker type (maker/stealth_play.py) and the Quietfoot & Daughter
example share. The rules are procibattle's stealth module; this draws the building (with a shader of its own that cuts
the walls down and knows what's lit and what you can see), whoever's in it, what they see and hear, and takes fingers,
keys, the mouse and a gamepad.

    class Night(night_view.NightView):
        def finish(self): ...               # out, with what you came for
        def happened(self, e): ...          # each of the mission's events
        def leaving(self): ...              # ImGui buttons in the menu, and on being caught: ways out

    night = Night(view, ctl)                                # ctl: a controls.Controls, bound to PADS
    for part, words in night.break_in(job, make): ...       # make() returns a stealth.Mission (for procgen.Loader)
    night.inside()
    if night.state == "play": night.play(f, dt)             # each frame
    night.tick(dt); night.draw_world(f, dt)
    night.hud(f); night.curtain(f)                          # in an ImGui frame, and in states "pause" and "caught":
    night.pause(f) or night.caught(f)
    night.quiet()
"""
import copy
import math
import random

import numpy as np
from andopy_gui import controls, hud, imgui, procgen, rumble, scene, talk, touch
from procibattle import stealth as S
from procibattle import voices

g = procgen.g
# what's on the touch screen, and where: on its side, and held upright
BUTTONS = {"use": (0.86, 0.62, 1.0, 0.90), "throw": (0.74, 0.72, 0.86, 0.96), "next": (0.76, 0.52, 0.86, 0.72),
           "run": (0.62, 0.78, 0.74, 1.0), "walk": (0.88, 0.42, 1.0, 0.62), "menu": (0.90, 0.0, 1.0, 0.16)}
TALL = {"use": (0.72, 0.76, 1.0, 0.89), "throw": (0.46, 0.79, 0.72, 0.90), "next": (0.50, 0.70, 0.72, 0.79),
        "run": (0.72, 0.89, 1.0, 1.0), "walk": (0.74, 0.66, 1.0, 0.76), "menu": (0.84, 0.0, 1.0, 0.08)}
PADS = {"a": ("@use", "Use"), "b": ("@throw", "Aim and throw"), "x": ("@walk", "Upright or creeping"),
        "y": ("@next", "Next in hand"), "rt": ("@run", "Run"), "start": ("@menu", "Menu")}
CUT = 1.62                                                      # how high the walls are shown (m)
SHORT = {"coin": "PENNY", "mouse": "MOUSE", "dart": "DART", "smoke": "SMOKE", "jammer": "HUM BOX",
         "biscuit": "BISCUIT"}
SAYS = {
    "huh": ["What was that?", "Is somebody there?", "Hm. Thought I saw something."],
    "search": ["Right. Have a look round.", "Somebody's in here. Find them!"],
    "spotted": ["You there! Stop!", "Oi! Stay where you are!", "Thief! Over here!"],
    "calm": ["Must have been the pipes.", "Nothing. I need more tea.", "Hearing things again."],
    "lostyou": ["Where did they go?", "They were right here!"],
    "found": ["Wake up! Who did this?", "He's asleep on the job. No, wait."],
    "woke": ["Ugh. My head.", "What time is it?"],
    "caught": ["Got you!", "That's quite far enough."]}
ODILE = {
    "in": ["In, and nobody saw.", "Soft feet, quick hands."],
    "task": ["There you are. You're going home.", "That's what we came for."],
    "ready": ["That's everything. Time to go.", "Now out, the way we came."],
    "loot": ["That belongs to somebody.", "Somebody will be glad of this."],
    "friend": ["Papa. It's me. Quietly, now.", "Papa! Keep close behind me."],
    "gotcard": ["A card. How kind."], "locked": ["Locked.", "Not without a card, or a pick."],
    "camera": ["It saw me. Move!"], "beam": ["Bother. The beam."], "alarm": ["That's torn it."],
    "slip": ["Smoke! Go, go!"], "won": ["Home, and a cup of something hot."]}
MOODS = {"spotted": "angry", "search": "angry", "found": "scared", "caught": "happy", "camera": "scared",
         "beam": "scared", "alarm": "scared", "slip": "scared", "friend": "happy", "won": "happy", "task": "happy"}
PRIORITY = {"caught": 6, "won": 6, "spotted": 5, "alarm": 5, "friend": 5, "slip": 5, "camera": 4, "beam": 4,
            "found": 4, "ready": 4, "search": 3, "lostyou": 3, "task": 3, "huh": 2, "calm": 2, "gotcard": 2, "loot": 1,
            "locked": 1, "woke": 1, "in": 1}


# --------------------------------------------------------------------------- the house

FS = """#version 300 es
precision mediump float;
in vec3 v_normal;
in highp vec3 v_world;
in vec2 v_uv;
in float v_lit;
uniform sampler2D tex, maps;
uniform vec4 tint;
uniform highp vec4 area;     // the maps' corner (x, z) and size
uniform float cut, glow, all_seen;
uniform vec3 night, lamp;
out vec4 frag;
void main() {
    if (v_world.y > cut) discard;
    if (cut < 50.0 && !gl_FrontFacing) {                     // the inside of something cut through
        frag = vec4(0.045, 0.055, 0.085, 1.0);
        return;
    }
    vec4 c = texture(tex, v_uv) * tint;
    if (c.a < 0.5) discard;
    vec3 n = normalize(v_normal);
    if (!gl_FrontFacing) n = -n;
    vec2 at = (v_world.xz + n.xz * 0.24 - area.xy) / area.zw;
    vec2 m = texture(maps, at).rg;                           // how lit it is, and whether you see it
    if (at.x < 0.0 || at.y < 0.0 || at.x > 1.0 || at.y > 1.0) m = vec2(0.1, 0.0);
    float shape = 0.62 + 0.38 * max(n.y, 0.0) + 0.12 * n.x - 0.08 * n.z;
    vec3 light = night * shape + lamp * m.r * m.r * shape;
    float lit = v_lit * clamp(1.0 - glow, 0.0, 1.0);
    vec3 rgb = mix(c.rgb * (1.0 + glow), c.rgb * light, lit);
    float seen = max(m.g, all_seen);
    float grey = dot(rgb, vec3(0.3, 0.59, 0.11));
    rgb = mix(mix(vec3(grey), rgb, 0.35) * vec3(0.42, 0.46, 0.58), rgb, seen);
    frag = vec4(rgb, 1.0);
}
"""


class NightRenderer(procgen.Renderer):
    """Draws by the site's own light, dimmer where you can't see, and nothing above `cut`."""

    def __init__(self):
        super().__init__()
        self.shader = scene.Shader(procgen._VS, FS)
        self.cut, self.maps, self.area, self.all_seen = 1e3, self.white, (0.0, 0.0, 1.0, 1.0), 1.0

    def resume(self):
        super().resume()
        self.maps.bind(1)
        s = self.shader
        s.set("maps", 1)
        s.set("area", self.area)
        s.set("cut", self.cut)
        s.set("all_seen", self.all_seen)
        s.set("night", (0.24, 0.29, 0.44))
        s.set("lamp", (1.02, 0.89, 0.68))
        s.set("tex", 0)
        return self

    def cut_at(self, height):
        self.cut = height
        self.shader.set("cut", height)


def picture_sheet():
    """Flat, ring, soft dot: cones and beams, sounds, shadows."""
    n = 96
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    d = np.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)
    out = []
    for a in (np.ones_like(d), np.clip(1 - np.abs(d - 0.9) * 14, 0, 1), np.clip(1 - d, 0, 1) ** 0.8):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


FLAT, RING, DOT = range(3)
RIGS, STILLS = {}, {}
FOLK = {                                                        # who's who: asset, variant, seeds, how they're dressed
    "you": ("characters/fantasy", "rogue", (7,), dict(body="slender", hair="ponytail", skin="skin_tan", armed=False)),
    "watch": ("characters/modern", "police", (1, 3), dict(armed=False)),
    "captain": ("characters/modern", "police", (4, 2), dict(body="broad", armed=False)),
    "clerk": ("characters/modern", "office", (1, 2, 4), dict(armed=False)),
    "dog": ("pets/pet", "shepherd", (1, 2), {}),
    # who you might be, and who might be waiting to be let out
    "papa": ("characters/modern", "civilian", (2,), dict(body="average", skin="skin_tan", hair="short",
                                                         hair_colour="hair_grey", armed=False)),
    "hood": ("characters/fantasy", "rogue", (3,), dict(body="average", armed=False)),
    "coat": ("characters/everyday", "leather_jacket", (4,), {}),
    "suit": ("characters/everyday", "smart_casual", (3,), {}),
    "runner": ("characters/everyday", "tracksuit", (5,), {}),
    "gran": ("characters/elders", "cardigan", (3,), {}),
    "professor": ("characters/everyday", "suit", (6,), dict(hair_colour="hair_grey")),
    "nurse": ("characters/modern", "medic", (2,), dict(armed=False))}
CLIPS = ["idle", "walk", "run", "sneak", "crouch", "die", "work", "hit", "sit", "wave"]


def rig(who, n=0):
    """Somebody to draw, made once: the nth of those who look the part."""
    asset, variant, seeds, kw = FOLK[who]
    k = who, seeds[n % len(seeds)]
    if k not in RIGS:
        m = procgen.build(asset, variant, k[1], **kw)
        q = RIGS[k] = procgen.Rig(m, clips=None if who == "dog" else procgen.clips(m, CLIPS))
        q.clips                                                 # (made now, while there's a loading screen)
        q.size = 1.0 if who == "dog" else (1.88 if who == "captain" else 1.75) / float(q.bounds[1][1] - q.bounds[0][1])
    return RIGS[k]


def prop(asset, joints=False):
    """A thing to draw, made once: (its Static or Rig, how high it is, how far its back is behind its middle)."""
    asset = tuple(asset)
    if asset not in STILLS:
        m = procgen.build(asset[0], asset[1], asset[2] if len(asset) > 2 else 1)
        q = procgen.Rig(m) if joints else procgen.Static(m)
        STILLS[asset] = q, float(q.bounds[1][1]), float(q.bounds[0][2])
    return STILLS[asset]


def without(model, keep):
    """A model with only some of its parts."""
    m = copy.copy(model)
    m.parts = {n: p for n, p in model.parts.items() if keep(n)}
    return m


class House:
    """A mission's building, as it's drawn."""

    def __init__(self, m):
        self.m, self.site = m, m.site
        self.still = self.doors = None

    def make(self):
        s = self.site
        yield 0.0, "Finding the plans"
        names = {p for d in s.doors for p in d.parts}
        self.still = procgen.Static(without(s.model, lambda n: n != "f0_ceiling" and n not in names))
        yield 0.35, "Counting the doors"
        self.doors = procgen.Rig(without(s.model, lambda n: n in names), clips={})
        self.size = s.w * S.CELL, s.h * S.CELL
        self.now = np.zeros((s.h, s.w, 4), np.float32)
        self.now[..., 0] = s.light
        self.tex = scene.Texture(np.zeros((s.h, s.w, 4), np.uint8), smooth=True, repeat=False, mipmaps=False)
        for k, t in enumerate(s.things):
            if t.asset:
                prop(t.asset, t.kind in ("camera", "safe", "locker", "vent", "fuse"))
            if getattr(t, "item", None):
                prop(t.item)
            if k % 6 == 0:
                yield 0.4 + 0.3 * k / len(s.things), "Learning where things are"
        prop(("security/prop", "beam_post", 1))
        self.crate = prop(("security/prop", "pedestal", 1))
        self.shutter = prop(("security/prop", "vent", 1), True)
        self.look(1.0)
        yield 0.75, "Watching who comes and goes"

    def close(self):
        for q in (self.still, self.doors):
            if q is not None:
                for mesh in q.parts.values() if isinstance(q, procgen.Rig) else [x for _, x in q.meshes]:
                    mesh.delete()

    def look(self, k):
        """Brings the maps of what's lit and what's seen up to date (k: how much of the way, 0..1)."""
        s, y = self.site, self.m.you
        seen = s.view(y.x, y.z, 26.0, self.m._solid, 240).astype(np.float32)
        near = np.pad(seen, 1, mode="edge")
        seen = (near[:-2, 1:-1] + near[2:, 1:-1] + near[1:-1, :-2] + near[1:-1, 2:] + seen * 2) / 6
        light = np.where(s.tall, 0.1, s.light)
        for grid, want in ((0, light), (1, np.clip(seen * 1.2, 0, 1))):
            self.now[..., grid] += (want - self.now[..., grid]) * k
        data = np.ascontiguousarray((np.clip(self.now, 0, 1) * 255).astype(np.uint8))
        self.tex.bind(1)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, 0, 0, s.w, s.h, g.GL_RGBA, g.GL_UNSIGNED_BYTE, data)

    def sees(self, x, z):
        i, j = self.site.cell(x, z)
        return self.now[j, i, 1] > 0.3


class Person:
    """How somebody's shown: which clip, how far into it, and since when you've been able to tell where they are."""

    def __init__(self, who, n=0):
        self.rig, self.who, self.clip, self.t, self.shown = rig(who, n), who, "idle", random.random() * 2, 0.0
        self.at = None

    def step(self, dt, clip, pace=1.0):
        if clip != self.clip:
            self.clip, self.t = clip, 0.0
        self.t += dt * pace

    def draw(self, r, x, z, yaw, tint=(1, 1, 1, 1), y=0.0):
        self.rig.draw(r, procgen.yaw_matrix(x, y, z, yaw, self.rig.size), clip=self.clip, time=self.t, tint=tint)


# --------------------------------------------------------------------------- the night on the screen

class NightView:
    """A night's work on the screen (see the module doc). state: "play", "pause" while its menu's open, or "caught"."""

    WHO = ("Odile", "woman", 4)                                 # who you are: a name, a voice and its seed
    HERS, THEIRS = ODILE, SAYS                                  # what you say, and what they do

    def __init__(self, view, ctl, own=None):
        """ctl: the view's controls.Controls. own(region): called with everything put on the touch layer."""
        self.ctl, self.pad, self.state = ctl, touch.layer(view), "play"
        pad, own = self.pad, own or (lambda region: region)
        self.touched = []                                       # short taps on the floor: [(x, y)]
        self.btn = {name: own(pad.button(area, name=name)) for name, area in BUTTONS.items()}
        self.stick = own(pad.stick((0.0, 0.36, 0.42, 1.0), radius=62, on_up=self.lifted))
        self.look = own(pad.drag((0.0, 0.0, 1.0, 1.0), max_fingers=2, on_up=self.lifted))
        self.m = self.house = self.job = None
        # hero, pal: how you look, and whoever you let out (of FOLK). second: you may go back to the last quiet moment.
        # levels: how sharp the watch is can be chosen in the menu
        self.hero, self.pal, self.second, self.levels = "you", "papa", True, True
        self.corner = ""                                        # a few more words under what's to be done
        self.radio = talk.Radio(gap=9.0, priority=PRIORITY)
        self.opt = {"speak": True, "music": True, "level": "normal"}
        self.cam = scene.Camera(fov=38, near=0.3, far=120)
        self.t, self.yaw, self.zoom, self.fade, self.after = 0.0, 0.0, 1.0, 0.0, 0.0
        self.msg, self.msg_t = "", 0.0
        self.tune = self.air = self.autopilot = None            # (autopilot: a stealth.Bot, to play it)
        self.ready = self.tall = self.upright = self.slipped = False
        self.aim, self.hand, self.rings, self.people, self.pinch = None, "coin", [], {}, None
        self.at = np.zeros(3)
        self.frames = 0

    def lifted(self, q):
        if q.duration < 0.35 and math.hypot(q.dx, q.dy) < 14 * self.pad.scale:
            self.touched.append((q.x, q.y))

    # -- what a game says

    def did(self, what, n=1):
        """Something worth an award: "coin" (somebody went to look at one), "dog" (made friends), "pick" (a lock) or
        "stow" (a sleeper, in a locker)."""

    def happened(self, e):
        """One of the mission's events, once it's been seen to."""

    def finish(self):
        """You're out, with what you came for, and there's been time to see it."""

    def leaving(self):
        """Buttons for the menu, and for being caught: ways out."""

    def basics(self):
        """What every night needs, made once: a generator, for procgen.Loader."""
        if self.ready:
            return
        yield 0.0, "Oiling the hinges"
        self.sheet, self.fx, self.r = picture_sheet(), procgen.Effects(), NightRenderer()
        for name in ("footstep_wood", "footstep_stone", "door_creak", "coin", "squeak", "alarm", "bark", "whine",
                     "lever", "ui_click", "chest_open", "pickup", "quest_complete", "fail", "whistle", "buzz", "rattle",
                     "bow_shot", "steam_hiss", "ui_error"):
            procgen.sound(name)
        yield 0.3, "Oiling the hinges"
        name, voice, n = self.WHO
        self.hers = voices.Barks(voices.voice(voice, n), voices.Language(12), self.HERS, False, MOODS, n)
        self.theirs = [voices.Barks(voices.voice("man", k), voices.Language(12), self.THEIRS, False, MOODS, k)
                       for k in (2, 5, 7)]
        for name in ("smoke", "dust", "sparks"):
            procgen.effect(name)
        self.ready = True

    def clear_up(self):
        if self.house is not None:
            self.house.close()
            self.house = None

    def quiet(self):
        """Stops everything that sounds."""
        for name in ("tune", "air"):
            v = getattr(self, name)
            if v is not None:
                v.stop()
            setattr(self, name, None)
        self.radio.stop()
        rumble.stop()

    # -- off to work

    def break_in(self, job, make):
        """Makes a job's building and everybody in it: a generator, for procgen.Loader. make() returns the
        stealth.Mission. Then inside()."""
        self.quiet()
        yield 0.0, "Reading the letter again"
        yield from self.basics()
        self.clear_up()
        self.job, m = job, make()
        yield 0.2, "Finding the plans"
        house = House(m)
        for part, text in house.make():
            yield 0.2 + 0.6 * part, text
        for k, q in enumerate(m.guards):
            rig(q.kind, q.id)
            yield 0.65 + 0.3 * k / len(m.guards), "Watching who comes and goes"
        rig(self.hero)
        rig(self.pal)
        self.m, self.house = m, house
        yield 1.0, "Ready"

    def inside(self):
        """In by the door: the night's yours."""
        self.state, self.after, self.slipped, self.upright = "play", 0.0, False, False
        self.yaw, self.zoom = self.m.you.yaw, 1.0
        self.hand = next((k for k in S.GADGETS if self.m.kit.get(k)), "coin")
        self.settle_in()
        if self.opt["music"]:
            self.tune = procgen.AdaptiveMusic("stealth", 5, volume=0.26, intensity=0.05)
        self.air = procgen.play("amb_night", 0.18, loop=True)
        self.say(self.job["title"], 4.0)
        self.speak("in")

    def settle_in(self):
        """After coming in, or going back to a quiet moment."""
        m = self.m
        self.fade, self.aim, self.rings, self.after = 1.0, None, [], 0.0
        self.people = {"you": Person(self.hero), "friend": Person(self.pal)}
        for q in m.guards:
            self.people[q.id] = Person(q.kind, q.id)
        self.fx.live.clear()
        self.at = np.array([m.you.x, 0.8, m.you.z])
        self.house.look(1.0)
        self.touched.clear()
        self.look.take()

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    def speak(self, event, who=None):
        if not self.opt["speak"]:
            return
        if who is None:
            self.radio.say(self.hers, event, self.WHO[0])
        elif who.kind != "dog":
            self.radio.say(self.theirs[who.id % 3], event, who.spec["title"])

    def noise(self, name, x, z, volume=0.5, pitch=1.0, reach=22.0):
        procgen.play(name, volume, pitch * random.uniform(0.94, 1.06), at=(x, 1.0, z), camera=self.cam,
                     reach=reach + 14)

    def ring(self, x, z, size, colour=(0.8, 0.9, 1.0), seconds=0.7):
        self.rings.append([x, z, size, colour, 0.0, seconds])

    # -- playing

    def steer(self, f, dt):
        """What the fingers, keys and sticks ask for: (move in the world, gait, whether use is held)."""
        self.tall = f.width < f.height
        dx, dy = self.ctl.look(self.look) if not self.ctl.mouse else self.look.take_pad()
        if self.ctl.mouse:
            self.look.take()
            x, y = self.ctl.pointer
            if self.ctl.down(1) and self.aim is None and self.dragged is not None:
                dx += x - self.dragged[0]
            self.dragged = x, y
        if len(self.look.fingers) == 2:                              # two fingers: closer or farther
            a, b = self.look.fingers
            wide = math.hypot(a.x - b.x, a.y - b.y)
            if self.pinch:
                self.zoom *= wide / max(1.0, self.pinch)
            self.pinch, dx = wide, 0.0
        else:
            self.pinch = None
        self.zoom = max(0.6, min(1.9, self.zoom * 1.1 ** self.ctl.wheel))
        turn = 0.35 * dx / self.pad.scale
        if self.aim is None or self.ctl.touch:
            self.yaw -= turn
        self.yaw += 110 * dt * self.ctl.axis(("e",), ("q",))
        a = math.radians(self.yaw)
        ahead, right = (math.sin(a), math.cos(a)), (-math.cos(a), math.sin(a))
        if self.aim is not None and self.ctl.pads.active:            # the right self.stick moves where it'll land
            k = 0.02 / self.pad.scale
            self.aim[0] += (right[0] * dx - ahead[0] * dy) * k
            self.aim[1] += (right[1] * dx - ahead[1] * dy) * k
        sx, sy = self.stick.value
        mx, my = sx + self.ctl.axis(("a", "left"), ("d", "right")), -sy + self.ctl.axis(("s", "down"), ("w", "up"))
        n = max(1.0, math.hypot(mx, my))
        mx, my = mx / n, my / n
        if self.btn["walk"].pressed or "c" in self.ctl.tapped:
            self.upright = not self.upright
        run = self.btn["run"].held or self.ctl.down("shift_l", "shift_r")
        gait = "run" if run else "walk" if self.upright else "sneak"
        return (right[0] * mx + ahead[0] * my, right[1] * mx + ahead[1] * my), gait, \
            self.btn["use"].held or self.ctl.down("f", "space")

    dragged = None

    def choose(self, step=0, name=None):
        """Takes the next thing in the satchel, or a certain one, in hand."""
        have = [k for k in S.GADGETS if self.m.kit.get(k)]
        if name is not None:
            if name in have:
                self.hand = name
            return name in have
        if have:
            k = have.index(self.hand) if self.hand in have else -1
            self.hand = have[(k + step) % len(have)]
        return bool(have)

    def floor_at(self, f, x, y):
        o, d = procgen.screen_ray(self.cam, f, x, y)
        p = procgen.ray_plane(o, d, 0.0)
        return None if p is None else [float(p[0]), float(p[2])]

    def throwing(self, f):
        """Aiming and letting go. Returns whether the use button has been taken for thinking better of it."""
        m, y = self.m, self.m.you
        for k, name in enumerate(S.GADGETS):
            if str(k + 1) in self.ctl.tapped and self.choose(name=name) and self.aim is None:
                self.take_aim()
        if self.btn["next"].pressed or "tab" in self.ctl.tapped:
            self.choose(1)
        press = self.btn["throw"].pressed or "g" in self.ctl.tapped
        if self.aim is None:
            if press or self.ctl.mouse and self.ctl.tap(3):
                self.take_aim()
            self.touched.clear()
            return False
        if self.ctl.mouse and not self.ctl.pads.active:
            self.aim = self.floor_at(f, *self.ctl.pointer) or self.aim
        reach, d = S.GADGETS[self.hand]["reach"], math.hypot(self.aim[0] - y.x, self.aim[1] - y.z)
        if d > reach:
            self.aim = [y.x + (self.aim[0] - y.x) * reach / d, y.z + (self.aim[1] - y.z) * reach / d]
        at = self.floor_at(f, *self.touched[-1]) if self.touched and self.ctl.touch else None
        self.touched.clear()
        never = self.btn["use"].pressed or "f" in self.ctl.tapped or "space" in self.ctl.tapped
        if never or self.ctl.mouse and self.ctl.tap(3) or m.hidden:
            self.aim, self.spent = None, True
            return True
        if at is not None or press or self.ctl.mouse and self.ctl.tap(1):
            m.throw(self.hand, tuple(at or self.aim))
            self.aim = None
            if not m.kit.get(self.hand):
                self.choose(1)
        return True

    spent = False                                               # use is still down from thinking better of it

    def take_aim(self):
        if self.m.hidden or not self.m.kit.get(self.hand) and not self.choose(1):
            procgen.play("ui_error", 0.3)
            return
        a = math.radians(self.m.you.yaw)
        self.aim = [self.m.you.x + math.sin(a) * 5, self.m.you.z + math.cos(a) * 5]

    def play(self, f, dt):
        """A frame's creeping, in state "play": opens the menu, or does what the player says."""
        if "p" in self.ctl.tapped or self.btn["menu"].pressed:
            self.state = "pause"
            rumble.stop()
        else:
            self.creep(f, dt)

    def creep(self, f, dt):
        m = self.m
        move, gait, use = self.steer(f, dt)
        self.spent = self.spent and use
        taken = self.throwing(f) or self.spent
        if self.autopilot is not None:
            self.autopilot.step(dt)
        elif not m.over:
            m.step(dt, move, gait, use and not taken)
        for e in m.pop_events():
            self.event(e)
        self.frames += 1
        if self.frames % 3 == 0:
            self.house.look(min(1.0, dt * 24))
        if isinstance(self.tune, procgen.AdaptiveMusic):
            self.tune.set(0.05 + 0.9 * m.tense)
        if m.over:
            self.after += dt
            if self.after > (1.3 if m.won else 1.6):
                rumble.stop()
                if m.won:
                    self.finish()
                else:
                    self.state = "caught"

    def event(self, e):
        kind, x, z, m = e["type"], e.get("x"), e.get("z"), self.m
        who = e.get("guard")
        sounds = {"locked": ("rattle", 0.4, 1.2), "card": ("ui_confirm", 0.3, 1.2), "gotcard": ("pickup", 0.4, 1.0),
                  "alarm": ("alarm", 0.5, 1.0), "camera": ("buzz", 0.5, 1.4), "beam": ("buzz", 0.5, 1.0),
                  "task": ("chest_open", 0.6, 1.0), "loot": ("coin", 0.4, 0.8), "switch": ("ui_click", 0.6, 0.7),
                  "fuse": ("lever", 0.7, 0.9), "console": ("ui_confirm", 0.5, 0.9), "picked": ("lever", 0.4, 1.7),
                  "hide": ("door_creak", 0.4, 1.3), "vent": ("rattle", 0.5, 0.8), "out": ("door_creak", 0.3, 1.5),
                  "stow": ("door_creak", 0.4, 1.1), "asleep": ("steam_hiss", 0.25, 1.6), "dart": ("bow_shot", 0.4, 1.5),
                  "squeak": ("squeak", 0.5, 1.2), "bark": ("bark", 0.8, 1.0), "friend": ("whine", 0.6, 1.1),
                  "sniff": ("whine", 0.4, 1.3), "slip": ("steam_hiss", 0.7, 0.9), "spotted": ("whistle", 0.6, 1.0)}
        if kind in sounds and x is not None:
            name, loud, pitch = sounds[kind]
            self.noise(name, x, z, loud, pitch, 40.0 if kind in ("alarm", "spotted", "bark") else 22.0)
        if kind == "step":
            if e["loud"] > 0:
                self.noise("footstep_wood", x, z, 0.3 if e["gait"] == "walk" else 0.55, 1.1)
                self.ring(x, z, e["loud"])
        elif kind == "tread":
            d = math.hypot(x - m.you.x, z - m.you.z)
            if d < 13:
                self.noise("footstep_stone", x, z, 0.35, 0.8, 9.0)
                if not m.knows(who):
                    self.ring(x, z, 1.1, (0.95, 0.8, 0.55), 0.5)
        elif kind == "door":
            self.noise("door_creak", x, z, 0.22, 1.3 if e["open"] else 1.0, 14.0)
        elif kind == "land":
            if e["gadget"] == "coin":
                self.noise("coin", x, z, 0.7)
                self.ring(x, z, 9.0, (1.0, 0.9, 0.5), 0.9)
            elif e["gadget"] == "smoke":
                self.noise("steam_hiss", x, z, 0.6, 0.8)
                for k in range(7):
                    a = k * 0.9
                    self.fx.spawn("smoke", (x + math.sin(a) * 0.8 * (k > 0), 0.9, z + math.cos(a) * 0.8 * (k > 0)), 2.4,
                                  hold=8.0, rise=0.02, color=(0.75, 0.8, 0.9, 0.8), speed=0.6)
        elif kind == "squeak":
            self.ring(x, z, 8.0, (1.0, 0.9, 0.5), 0.7)
        elif kind == "huh":
            if e.get("why") == "coin":
                self.did("coin")
            self.speak("huh", who)
        elif kind in ("search", "calm", "lostyou", "found", "woke"):
            self.speak(kind, who)
        elif kind == "spotted":
            rumble.play("jolt")
            self.speak(kind, who)
        elif kind == "caught":
            rumble.play("fail")
            self.speak(kind, who)
        elif kind == "friend":
            if who is not None:
                self.did("dog")
                self.say("Friends for life.")
        elif kind == "task":
            rumble.play("tap")
            t = e["thing"]
            self.speak("friend" if t.kind == "friend" else "task" if e["left"] else "ready")
            self.say("Now get out by any way out." if not e["left"] else f"{t.label.capitalize()}: got it.")
            self.fx.spawn("sparks", (x, 1.2, z), 1.0)
        elif kind == "loot":
            rumble.play("tick")
            self.speak(kind)
            self.say(f"{e['thing'].label.capitalize()}. Worth {e['thing'].price} to its owner.")
        elif kind == "slip":
            self.slipped = True
            rumble.play("strike")
            self.speak(kind)
        elif kind == "picked":
            self.did("pick")
            rumble.play("tick")
        elif kind == "stow":
            self.did("stow")
        elif kind == "locked":
            self.speak(kind)
            self.say({"key": "Locked: hold use to pick it.", "card": "It wants a card. Somebody here has one."}.get(
                e["lock"], "Not that way: there's no getting out until the job's done."))
        elif kind == "console":
            self.say("The cameras and beams are off.")
        elif kind == "fuse":
            self.say("The hall goes dark." if not e["on"] else "Let there be light.")
        elif kind == "wait":
            self.say(f"Wait for {next(t for t in m.tasks if t.kind == 'friend').label}.")
        elif kind == "nothing":
            procgen.play("ui_error", 0.12)
        elif kind in ("gotcard", "camera", "beam", "alarm"):
            self.speak(kind)
        elif kind == "won":
            rumble.play("success")
            procgen.play("quest_complete", 0.5)
            self.speak("won")
        elif kind == "lost":
            procgen.play("fail", 0.5)
        self.happened(e)

    # -- drawing the house

    def place_camera(self, dt):
        y = self.m.you
        a = math.radians(self.yaw)
        ahead = np.array([math.sin(a), 0.0, math.cos(a)])
        want = np.array([y.x, 0.8, y.z]) + ahead * 0.8
        if self.aim is not None:
            want = want + (np.array([self.aim[0], 0.8, self.aim[1]]) - want) * 0.3
        self.at += (want - self.at) * min(1.0, dt * 6)
        far, tilt = (21.0 if self.tall else 16.0) / self.zoom, math.radians(57)
        self.cam.target = tuple(self.at)
        self.cam.position = tuple(self.at - ahead * far * math.cos(tilt) + np.array([0, far * math.sin(tilt), 0]))

    def tick(self, dt):
        """What goes on whether anybody's creeping or not: the words, and the sounds of it."""
        self.t += dt
        self.radio.update(dt)
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.6)
        if self.tune is not None:
            self.tune.update(dt) if isinstance(self.tune, procgen.AdaptiveMusic) else self.tune.update()

    def draw_world(self, f, dt):
        """The building, and whoever's in it."""
        dt = dt if self.state == "play" else 0.0
        self.fx.step(dt)
        self.draw_house(f, dt)

    def curtain(self, f):
        """The dark of coming in, over the picture."""
        if self.fade > 0:
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((8, 9, 14), self.fade))

    def draw_house(self, f, dt):
        s, h = self.site, self.house
        self.place_camera(dt)
        scene.clear((0.028, 0.034, 0.058, 1))
        r = self.r
        r.cut, r.maps, r.area, r.all_seen = CUT, h.tex, (s.x0, s.z0, *h.size), 0.0
        r.begin(self.cam, f, cull=False)
        h.still.draw(r)
        h.doors.draw(r, joints={p: k * d.open for d in s.doors for p, k in d.parts.items()})
        self.draw_things(r)
        r.cut_at(1e3)
        self.draw_people(r, dt)
        self.draw_floor(r, dt)
        self.fx.draw(r)

    def draw_things(self, r):
        s, m = self.site, self.m
        for t in s.things:
            if t.kind == "beam":
                x0, z0, x1, z1 = t.line
                yaw = 90.0 if abs(x1 - x0) > abs(z1 - z0) else 0.0
                post = prop(("security/prop", "beam_post", 1))[0]
                post.draw(r, procgen.yaw_matrix(x0, 0, z0, yaw))
                post.draw(r, procgen.yaw_matrix(x1, 0, z1, yaw + 180))
                continue
            if t.kind == "friend" or not t.asset:
                continue
            if t.kind == "loot":                                # on a little stand
                if not t.done:
                    self.item(r, t.asset, t.x, 0.62, t.z, 1.7)
                self.crate[0].draw(r, procgen.yaw_matrix(t.x, 0, t.z, t.yaw, 0.6))
                continue
            q, _, back = prop(t.asset, t.kind in ("camera", "safe", "locker", "vent", "fuse"))
            a = math.radians(t.yaw)
            off = -back - 0.02 if t.kind in ("cover", "desk", "console") else 0.0       # its back to the wall
            at = procgen.yaw_matrix(t.x + math.sin(a) * off, t.y, t.z + math.cos(a) * off, t.yaw)
            if isinstance(q, procgen.Rig):
                near = self.busy_with(t)
                amount = {"camera": math.radians(getattr(t, "turn", 0.0)), "safe": -1.7 * (t.done or near * 0.2),
                          "locker": -1.3 * near, "vent": 1.2 * near, "fuse": 0.0 if t.on else 2.2}[t.kind]
                joints = {j["part"]: amount if abs(j["range"][0]) + abs(j["range"][1]) > 0 else 0.0
                          for j in q.model.meta.get("joints", [])}
                q.draw(r, at, joints=joints)
            else:
                q.draw(r, at)
            if getattr(t, "item", None) and not t.done and t.kind in ("pedestal", "desk"):
                high = 1.05 if t.kind == "pedestal" else 0.76
                self.item(r, t.item, t.x + math.sin(a) * off, high, t.z + math.cos(a) * off, 1.8)
        for q in m.toys:
            k = min(1.0, q["age"] / max(1e-3, q["fly"]))
            x, z = q["x0"] + (q["x"] - q["x0"]) * k, q["z0"] + (q["z"] - q["z0"]) * k
            y = 0.9 * (1 - k) + 1.4 * k * (1 - k) * 2 + 0.03
            asset = {"coin": ("items/treasure", "coin", 1), "biscuit": ("items/consumable", "bread", 1),
                     "smoke": ("items/consumable", "bottle", 1), "mouse": ("pets/pet", "hamster", 1),
                     "jammer": ("items/treasure", "data_chip", 1)}[q["kind"]]
            size = {"coin": 4.0, "mouse": 1.6}.get(q["kind"], 1.8)
            prop(asset)[0].draw(r, procgen.yaw_matrix(x, y, z, q["yaw"] + (900 * k if k < 1 else 0), size))

    @property
    def site(self):
        return self.m.site

    @property
    def crate(self):
        return self.house.crate

    def busy_with(self, t):
        """How far along you are with something, 0..1."""
        b, y = self.m.you.busy, self.m.you
        if y.place is t and t.kind == "vent":
            return 0.0
        return min(1.0, b[2] / b[3]) if b is not None and b[1] is t and b[3] > 0 else 0.0

    def item(self, r, asset, x, y, z, size):
        q, high, _ = prop(asset)
        size = min(size, 0.5 / max(0.05, high)) if high * size > 0.5 else size
        q.draw(r, procgen.yaw_matrix(x, y + 0.03 + 0.03 * math.sin(self.t * 2), z, self.t * 50 % 360, size),
               tint=(1.35, 1.35, 1.35, 1))

    def draw_people(self, r, dt):
        m, y = self.m, self.m.you
        you = self.people["you"]
        if not m.hidden:
            still = "crouch" if y.gait == "sneak" and not self.upright else "idle"
            clip = "work" if y.busy is not None and y.busy[3] > 0 else y.gait if y.moving else still
            you.step(dt, clip, {"sneak": 1.0, "walk": 1.4, "run": 1.5}.get(clip, 1.0))
            you.draw(r, y.x, y.z, y.yaw, (1.25, 1.25, 1.3, 1))
        pal = m.friend or next((t for t in m.tasks if t.kind == "friend"), None)
        if pal is not None:
            q = self.people["friend"]
            moving = q.at is not None and math.hypot(pal.x - q.at[0], pal.z - q.at[1]) > 0.3 * dt
            q.at = pal.x, pal.z
            q.step(dt, "sneak" if moving else "idle")
            q.draw(r, pal.x, pal.z, pal.yaw, (1.15, 1.15, 1.15, 1))
        for w in m.guards:
            q = self.people[w.id]
            q.shown = 0.35 if m.knows(w) or w.friend else max(0.0, q.shown - dt)
            if q.shown <= 0 or w.stowed:
                continue
            if not w.up:
                clip = "die"
            elif w.speed > 0.1:
                clip = "run" if w.state == "chase" else "walk"
            else:
                clip = "work" if w.state == "fuss" else "hit" if w.state == "daze" else "idle"
            q.step(dt, clip)
            q.draw(r, w.x, w.z, w.yaw, (1.45, 1.1, 0.95, 1) if w.kind == "captain" else (1.1, 1.1, 1.15, 1))

    def draw_floor(self, r, dt):
        """Shadows, what people see, what they hear, beams, where a throw will land."""
        m, s, y = self.m, self.m.site, self.m.you
        quads, frames, tints = [], [], []

        def flat(x, z, size, frame, tint, high=0.03):
            quads.append([(x - size, high, z - size), (x + size, high, z - size), (x + size, high, z + size),
                          (x - size, high, z + size)])
            frames.append(frame)
            tints.append(tint)
        for w in [y] * (not m.hidden) + [w for w in m.guards if self.people[w.id].shown > 0 and not w.stowed]:
            flat(w.x, w.z, 0.55, DOT, (0, 0, 0, 0.55))
        eyes = [(w.x, w.z, w.eyes, w.spec["half"], w.spec["reach"] * m.level["sight"], w.aware,
                 w.state in ("chase", "tell")) for w in m.guards
                if self.people[w.id].shown > 0 and w.up and not w.friend and w.state != "daze"]
        eyes += [(t.x, t.z, t.yaw + t.turn, t.half, t.reach, t.aware, t.aware > 0.8) for t in s.of("camera")
                 if t.live and self.house.sees(t.ax, t.az)]
        for x, z, yaw, half, reach, aware, hot in eyes:
            a, far, b0, b1 = s.fan(x, z, yaw, half, reach, 25, m._solid)
            colour = (1.0, 0.25, 0.18) if hot else (1.0, 0.9 - 0.45 * min(1.0, aware * 1.6), 0.4 - 0.2 * aware)
            ux, uz = np.sin(a), np.cos(a)
            for near, out, alpha in ((np.zeros_like(far), b0, 0.24), (b0, b1, 0.08), (b1, far, 0.24)):
                for k in range(len(a) - 1):
                    if out[k] - near[k] < 0.05 and out[k + 1] - near[k + 1] < 0.05:
                        continue
                    quads.append([(x + ux[i] * d, 0.045, z + uz[i] * d) for i, d in (
                        (k, near[k]), (k, out[k]), (k + 1, out[k + 1]), (k + 1, near[k + 1]))])
                    frames.append(FLAT)
                    tints.append((*colour, alpha))
        for q in self.rings:
            q[4] += dt
            k = q[4] / q[5]
            if k < 1:
                flat(q[0], q[1], q[2] * (0.25 + 0.75 * k), RING, (*q[3], 0.55 * (1 - k)), 0.06)
        self.rings = [q for q in self.rings if q[4] < q[5]]
        for t in s.of("beam"):
            if t.lit:
                x0, z0, x1, z1 = t.line
                n = math.hypot(x1 - x0, z1 - z0) or 1.0
                ox, oz = (z1 - z0) / n, -(x1 - x0) / n          # across it: they lie flat, to be seen from above
                for high, wide, alpha in ((0.04, 0.22, 0.3), (0.35, 0.03, 0.95), (0.8, 0.03, 0.95),
                                          (1.25, 0.03, 0.95)):
                    a, b = ox * wide, oz * wide
                    quads.append([(x0 - a, high, z0 - b), (x1 - a, high, z1 - b), (x1 + a, high, z1 + b),
                                  (x0 + a, high, z0 + b)])
                    frames.append(FLAT)
                    tints.append((1.0, 0.15, 0.12, alpha))
        for q in m.toys:
            if q["kind"] == "jammer":
                flat(q["x"], q["z"], 7.0, RING, (0.4, 0.8, 1.0, 0.25 + 0.15 * math.sin(self.t * 9)), 0.05)
        if self.aim is not None:
            tx, tz = m.lands(self.hand, self.aim)
            flat(tx, tz, 0.5, RING, (0.6, 1.0, 0.7, 0.95), 0.07)
            n = 9
            for k in range(1, n):
                x, z = y.x + (tx - y.x) * k / n, y.z + (tz - y.z) * k / n
                flat(x, z, 0.09, DOT, (0.6, 1.0, 0.7, 0.9), 0.07)
        if m.ready:
            for d in m.ways_out():
                flat(*s.inside(d, 0.7), 0.8 + 0.12 * math.sin(self.t * 4), RING, (0.4, 1.0, 0.6, 0.9), 0.06)
        if quads:
            r.quads(self.sheet, quads, frames, tints)

    # -- what's written over it

    def hud(self, f):
        """What's written over it, and the buttons."""
        for name, area in (TALL if self.tall else BUTTONS).items():
            self.btn[name].area = area
        m, y, dl = self.m, self.m.you, imgui.get_background_draw_list()
        k = self.pad.scale
        w, h = f.width, f.height
        for q in m.guards:                                      # what's on people's minds
            if self.people[q.id].shown <= 0 and q.state != "chase" or q.stowed or q.friend:
                continue
            (x, z), behind = hud.project(self.cam, f, (q.x, 2.1 if q.kind != "dog" else 1.2, q.z))
            if behind:
                continue
            if not q.up:
                hud.text(dl, (x, z), (170, 190, 255), "zz" + "z" * int(self.t * 1.5 % 3), 14 * k, centre=True)
            elif q.state in ("chase", "tell"):
                dl.add_circle_filled((x, z), 13 * k, hud.col((190, 35, 25), 0.95))
                hud.text(dl, (x, z), (255, 245, 235), "!", 22 * k, centre=True)
            elif q.aware > 0.03 or q.state in ("look", "search"):
                dl.add_circle_filled((x, z - 9 * k), 11 * k, hud.col((150, 105, 20), 0.9))
                hud.text(dl, (x, z - 9 * k), (255, 245, 215), "?", 18 * k, centre=True)
                hud.bar(dl, (x - 16 * k, z + 5 * k, x + 16 * k, z + 10 * k), q.aware, colour=(255, 170, 60))
        for t in m.tasks:                                       # where to go
            if not t.done:
                hud.marker(dl, self.cam, f, (t.x, 1.5, t.z), "", (250, 205, 90),
                           math.hypot(t.x - y.x, t.z - y.z), margin=44 * k, size=8 * k)
        if m.ready:
            d = min(m.ways_out(), key=lambda d: math.hypot(d.x - y.x, d.z - y.z))
            hud.marker(dl, self.cam, f, (d.x, 1.5, d.z), "Out", (120, 235, 150), math.hypot(d.x - y.x, d.z - y.z),
                       margin=44 * k, size=9 * k)
        x, top = 12 * k, 14 * k
        for t in m.tasks:
            hud.text(dl, (x, top), (140, 220, 150) if t.done else (240, 236, 220),
                     ("Done: " if t.done else "") + (t.what if t.kind != "friend" else f"Find {t.label}"), 15 * k)
            top += 19 * k
        if m.ready:
            hud.text(dl, (x, top), (120, 235, 150), "Get out", 15 * k)
            top += 19 * k
        found = f"{m.found} of {len(m.loot)} little things" + (f", {m.cards} card" if m.cards else "")
        if self.corner:
            found += f", {self.corner}"
        hud.text(dl, (x, top), (190, 200, 215), found, 13 * k)
        self.seen_meter(dl, w / 2, 20 * k, k)
        if m.alarm > 0:
            hud.text(dl, (w / 2, 46 * k), (255, 100, 80), f"ALARM {math.ceil(m.alarm)}", 17 * k, centre=True)
        if self.msg_t > 0:
            hud.text(dl, (w / 2, h * 0.2), (246, 240, 220), self.msg, 17 * k, centre=True,
                     alpha=min(1.0, self.msg_t * 2))
        got, base = m.target(), h * (0.60 if self.tall else 0.70)
        if self.aim is not None:
            how = self.ctl.prompt("@throw", "G", "THROW")
            if self.ctl.touch or self.ctl.mouse and not self.ctl.pads.active:
                how = "tap where, or THROW" if self.ctl.touch else "click"
            hud.text(dl, (w / 2, base), (190, 250, 200),
                     f"{S.GADGETS[self.hand]['title']}: {how}   ({self.ctl.prompt('@use', 'F', 'USE')}: never mind)",
                     15 * k, centre=True)
        elif got is not None and not m.over:
            words = f"{'Hold ' if got[3] else ''}{self.ctl.prompt('@use', 'F', 'USE')}: {got[2]}"
            hud.text(dl, (w / 2, base), (240, 244, 236), words, 16 * k, centre=True)
            if y.busy is not None and y.busy[3] > 0:
                hud.bar(dl, (w / 2 - 70 * k, base + 14 * k, w / 2 + 70 * k, base + 22 * k), y.busy[2] / y.busy[3],
                        colour=(140, 220, 150))
        if not self.ctl.touch:
            n = m.kit.get(self.hand, 0)
            hud.text(dl, (12 * k, h - 24 * k), (225, 225, 215), f"{S.GADGETS[self.hand]['title']} x{n}", 15 * k)
        self.buttons(dl, k, got)
        self.radio.draw(f, (w / 2, h * (0.26 if self.ctl.touch else 0.80)),      # (the bottom's for thumbs)
                        min(w * (0.9 if self.tall else 0.55), 460 * k))

    def seen_meter(self, dl, x, y, k):
        """How easily you're seen: hidden, in the dark, in the light."""
        m = self.m
        lit = 0.0 if m.hidden else m.you.light * {"sneak": 0.62, "walk": 1.0, "run": 1.0}[m.you.gait]
        word = "HIDDEN" if m.hidden else "DARK" if lit < 0.22 else "DIM" if lit < 0.5 else "IN THE LIGHT"
        colour = (120, 150, 220) if lit < 0.22 else (210, 200, 140) if lit < 0.5 else (255, 225, 120)
        hud.bar(dl, (x - 60 * k, y - 4 * k, x + 60 * k, y + 4 * k), min(1.0, lit * 1.4), colour=colour)
        hud.text(dl, (x, y + 13 * k), colour, word, 12 * k, centre=True)

    def buttons(self, dl, k, got):
        if not self.ctl.touch:
            return
        dark = (22, 28, 44)
        if self.stick.fingers:
            c, (sx, sy), r = self.stick.center, self.stick.value, self.stick.radius_px
        else:
            x0, y0, x1, y1 = self.stick.rect()
            c, (sx, sy), r = ((x0 + x1) / 2, y0 + (y1 - y0) * 0.62), (0.0, 0.0), self.stick.radius_px
        dl.add_circle(c, r, hud.col((230, 235, 235), 0.35), 40, 2.0)
        dl.add_circle_filled((c[0] + sx * r, c[1] + sy * r), r * 0.42, hud.col((230, 235, 235), 0.35))
        n = self.m.kit.get(self.hand, 0)
        for name, label, col in (("use", "CANCEL" if self.aim is not None else "USE", (40, 120, 70) if got else dark),
                                 ("throw", "THROW", (120, 95, 30) if n else dark),
                                 ("next", f"{SHORT[self.hand]} {n}", dark), ("run", "RUN", (110, 50, 45)),
                                 ("walk", "CREEP" if self.upright else "UPRIGHT", dark), ("menu", "MENU", dark)):
            btn = self.btn[name]
            x0, y0, x1, y1 = btn.rect()
            c, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.46
            dl.add_circle_filled(c, r, hud.col(col, 0.85 if btn.held else 0.6))
            hud.text(dl, c, (244, 244, 236), label, min(14 * k, r * 3.0 / max(4, len(label))), centre=True)

    # -- its windows

    def window(self, f, title, width=460, x=0.5, y=0.5, height=0):
        imgui.set_next_window_pos((f.width * x, f.height * y), imgui.Cond_.always, (x, y))
        imgui.set_next_window_size((min(width, f.width - 12), height))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 8))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def note(self, text, colour=(0.62, 0.66, 0.72, 1)):
        imgui.push_style_color(imgui.Col_.text, colour)
        imgui.text_wrapped(text)
        imgui.pop_style_color()

    def options(self):
        if self.levels:
            imgui.text("The night watch:")
        for name, q in S.LEVELS.items() if self.levels else ():
            imgui.same_line()
            if imgui.radio_button(q["title"], self.opt["level"] == name):
                self.opt["level"] = name
                if self.m is not None:
                    self.m.level, self.m.level_name = q, name
        _, self.opt["speak"] = imgui.checkbox("People talk", self.opt["speak"])
        was = self.opt["music"]
        _, self.opt["music"] = imgui.checkbox("Music", was)
        if was and not self.opt["music"] and self.tune is not None:
            self.tune.stop()
            self.tune = None
        controls.option(self.ctl)

    def pause(self, f):
        """The menu over a night."""
        self.window(f, self.job["title"])
        imgui.text_wrapped(self.job["about"])
        go = imgui.button("Back to it", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in self.ctl.tapped:
            self.state = "play"
            self.look.take()
        self.options()
        if imgui.button("Start the job again", (-1, 36)):
            self.back(True)
        self.leaving()
        imgui.end()

    def back(self, start=False):
        """To the last quiet moment, or the door."""
        self.m.retry(start)
        self.m.pop_events()
        self.state = "play"
        self.settle_in()

    def caught(self, f):
        """What's to be done about it."""
        self.window(f, "Caught", 400)
        self.note(self.m.reason, (1, 0.6, 0.5, 1))
        if self.second:
            go = imgui.button("Back to the last quiet moment", (-1, 46))
            imgui.set_item_default_focus()
            if go:
                self.back()
        if imgui.button("Start the job again", (-1, 38)):
            self.back(True)
        self.leaving()
        imgui.end()
