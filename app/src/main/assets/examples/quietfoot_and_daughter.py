"""Quietfoot & Daughter: a sneaking game (procibattle's stealth module for the buildings, the people who watch them and
the business; its venue, security, character and pet kits for the art; drawn with andopy_gui.procgen and a shader of its
own that cuts the walls down and knows what's lit and what you can see).

Ambrose Crake has half the town's treasures and none of the receipts. You are Odile Quietfoot, and your family takes
things back for their owners. Creep in at night, keep out of the yellow cones, find what you came for and get out by
the way you came. The dark hides you; so does anything waist-high while you creep. Nobody hears you creeping, but they
do hear you walk, and everybody hears you run. Come up behind a watchman and there's drowse powder; put him in a locker
before somebody trips over him. Pennies, smoke and a clockwork mouse do the rest.

Touch: the left thumb walks. Hold USE to do what it says: locks, safes, lockers, vents, lights. RUN is held, UPRIGHT
goes from creeping to walking and back. THROW takes aim with what's shown: tap the floor (or THROW again) to let go,
USE to think better of it; NEXT changes what's in your hand. Drag to turn the view, pinch to come closer.
Keys and mouse: W A S D walk, Shift runs, C is upright or creeping, F or Space is held to use, Q and E (or a drag with
the left button) turn the view, the wheel comes closer. 1 to 6 or Tab choose what to throw, the right button takes aim
and the left one throws; Escape is the menu.
A gamepad: the left stick walks, the right one turns the view (or aims), A is held to use, RT runs, X is upright or
creeping, B takes aim and throws, Y changes what's in your hand, Start is the menu.
"""
import copy
import math
import random

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, procgen, rumble, saves, scene, talk, touch
from procibattle import stealth as S
from procibattle import voices

g = procgen.g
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
BADGES = awards.Awards("quietfoot_and_daughter", [
    awards.Award("first", "Open for Business", "Finish a job", icon="quest"),
    awards.Award("ghost", "Like a Draught", "Finish a job without anybody ever knowing", icon="shield"),
    awards.Award("gentle", "Let Them Work", "Finish five jobs without putting anybody to sleep", icon="like", goal=5),
    awards.Award("stow", "Tidy Up After Yourself", "Put ten sleepers away in lockers", icon="bag", goal=10),
    awards.Award("dog", "Good Dog", "Make friends with a guard dog", icon="favourite"),
    awards.Award("papa", "Family Business", "Bring your father home", icon="home"),
    awards.Award("coin", "Penny for Your Thoughts", "Send somebody to look at 25 pennies", icon="coin", goal=25),
    awards.Award("pick", "Skeleton Key", "Pick 20 locks", icon="unlock", goal=20),
    awards.Award("whisker", "By a Whisker", "Slip out of somebody's hands and still finish the job", icon="luck"),
    awards.Award("back", "Returned to Sender", "Give back 50 things", icon="treasure", goal=50),
    awards.Award("stars", "The Whole Firm Is Proud", "Three stars on all ten of the family's jobs", icon="trophy"),
    awards.Award("crown", "Crake's Comeuppance", "Finish the last of the family's jobs", icon="boss")])

view = gl.window("Quietfoot & Daughter")
ui = imgui.Renderer(view)
pad = touch.layer(view)
touched = []                                                    # short taps on the floor: [(x, y)]


def lifted(q):
    if q.duration < 0.35 and math.hypot(q.dx, q.dy) < 14 * pad.scale:
        touched.append((q.x, q.y))


use_btn = pad.button((0.86, 0.62, 1.0, 0.90), name="use")
throw_btn = pad.button((0.74, 0.72, 0.86, 0.96), name="throw")
next_btn = pad.button((0.76, 0.52, 0.86, 0.72), name="next")
run_btn = pad.button((0.62, 0.78, 0.74, 1.0), name="run")
walk_btn = pad.button((0.88, 0.42, 1.0, 0.62), name="walk")
menu_btn = pad.button((0.90, 0.0, 1.0, 0.16), name="menu")
TALL = {use_btn: (0.72, 0.76, 1.0, 0.89), throw_btn: (0.46, 0.79, 0.72, 0.90), next_btn: (0.50, 0.70, 0.72, 0.79),
        run_btn: (0.72, 0.89, 1.0, 1.0), walk_btn: (0.74, 0.66, 1.0, 0.76), menu_btn: (0.84, 0.0, 1.0, 0.08)}
WIDE = {b: b.area for b in TALL}                                # (where the buttons go, held upright or on its side)
stick = pad.stick((0.0, 0.36, 0.42, 1.0), radius=62, on_up=lifted)
look = pad.drag((0.0, 0.0, 1.0, 1.0), max_fingers=2, on_up=lifted)
ctl = controls.Controls(view, lock=False)
ctl.pads.bind({"a": ("@use", "Use"), "b": ("@throw", "Aim and throw"), "x": ("@walk", "Upright or creeping"),
               "y": ("@next", "Next in hand"), "rt": ("@run", "Run"), "start": ("@menu", "Menu")})
tapped = ctl.tapped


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
    "papa": ("characters/modern", "civilian", (2,), dict(body="average", skin="skin_tan", hair="short",
                                                         hair_colour="hair_grey", armed=False))}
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


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"                                    # title, loading, shop, play, pause, caught, result
        self.slot = saves.Slot("quietfoot_and_daughter")
        self.firm = self.m = self.house = self.loader = self.job = self.result = self.tab = None
        self.radio = talk.Radio(gap=9.0, priority=PRIORITY)
        self.opt = {"speak": True, "music": True, "level": "normal"}
        self.cam = scene.Camera(fov=38, near=0.3, far=120)
        self.t, self.yaw, self.zoom, self.fade, self.after = 0.0, 0.0, 1.0, 0.0, 0.0
        self.msg, self.msg_t = "", 0.0
        self.tune = self.air = self.autopilot = None
        self.ready = self.tall = self.upright = self.slipped = False
        self.aim, self.hand, self.rings, self.people, self.pinch = None, "coin", [], {}, None
        self.at = np.zeros(3)
        self.frames = 0

    # -- the shop

    def begin(self, firm):
        self.firm = firm
        self.hers = voices.Barks(voices.voice("woman", 4), voices.Language(12), ODILE, False, MOODS, 4)
        self.theirs = [voices.Barks(voices.voice("man", k), voices.Language(12), SAYS, False, MOODS, k)
                       for k in (2, 5, 7)]
        self.load(self.open_up(), self.home, "Opening the shop")

    def load(self, steps, then, title):
        self.quiet()
        self.loader, self.then, self.state = procgen.Loader(steps, title), then, "loading"

    def basics(self):
        if self.ready:
            return
        yield 0.0, "Oiling the hinges"
        self.sheet, self.fx, self.r = picture_sheet(), procgen.Effects(), NightRenderer()
        for name in ("footstep_wood", "footstep_stone", "door_creak", "coin", "squeak", "alarm", "bark", "whine",
                     "lever", "ui_click", "chest_open", "pickup", "quest_complete", "fail", "whistle", "buzz", "rattle",
                     "bow_shot", "steam_hiss", "ui_error"):
            procgen.sound(name)
        yield 0.3, "Oiling the hinges"
        for name in ("smoke", "dust", "sparks"):
            procgen.effect(name)
        rig("you")
        self.ready = True

    def open_up(self):
        for part, text in self.basics():
            yield part * 0.5, text
        self.clear_up()
        yield 0.5, "Putting the kettle on"
        rig("papa")
        self.shop = [(prop(("modern/furniture", v, k)), at) for v, k, at in (
            ("desk", 1, (-1.3, 0, 0.2, 180)), ("sofa_2", 2, (2.2, 0, -1.7, 0)), ("bookshelf", 1, (-3.2, 0, -2.3, 0)),
            ("floor_lamp", 1, (3.4, 0, -1.7, 0)),
            ("armchair", 3, (2.9, 0, 0.5, 250)))]
        yield 1.0, "Ready"

    def home(self):
        self.state, self.fade, self.m, self.autopilot = "shop", 1.0, None, None
        self.jobs = self.firm.offers()
        if self.opt["music"]:
            self.tune = procgen.Music("tavern", 11, volume=0.10)
        self.save()

    def save(self):
        a = self.firm
        done = sum(1 for q in S.JOBS if q["key"] in a.stars)
        self.slot.write({"firm": a.to_dict(), "opt": dict(self.opt)},
                        f"night {a.nights + 1}, {done} of {len(S.JOBS)} family jobs, {a.money:,} crowns")

    def clear_up(self):
        if self.house is not None:
            self.house.close()
            self.house = None

    def quiet(self):
        for name in ("tune", "air"):
            v = getattr(self, name)
            if v is not None:
                v.stop()
            setattr(self, name, None)
        self.radio.stop()
        rumble.stop()

    # -- off to work

    def take(self, job):
        self.job = job
        self.load(self.break_in(job), self.inside, f"{job['title']}, {job['place']}")

    def break_in(self, job):
        yield 0.0, "Reading the letter again"
        self.clear_up()
        m = self.firm.mission(job, self.opt["level"])
        yield 0.2, "Finding the plans"
        house = House(m)
        for part, text in house.make():
            yield 0.2 + 0.6 * part, text
        for k, q in enumerate(m.guards):
            rig(q.kind, q.id)
            yield 0.65 + 0.3 * k / len(m.guards), "Watching who comes and goes"
        rig("papa")
        self.m, self.house = m, house
        yield 1.0, "Ready"

    def inside(self):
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
        self.people = {"you": Person("you"), "friend": Person("papa")}
        for q in m.guards:
            self.people[q.id] = Person(q.kind, q.id)
        self.fx.live.clear()
        self.at = np.array([m.you.x, 0.8, m.you.z])
        self.house.look(1.0)
        touched.clear()
        look.take()

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    def speak(self, event, who=None):
        if not self.opt["speak"]:
            return
        if who is None:
            self.radio.say(self.hers, event, "Odile")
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
        dx, dy = ctl.look(look) if not ctl.mouse else look.take_pad()
        if ctl.mouse:
            look.take()
            x, y = ctl.pointer
            if ctl.down(1) and self.aim is None and self.dragged is not None:
                dx += x - self.dragged[0]
            self.dragged = x, y
        if len(look.fingers) == 2:                              # two fingers: closer or farther
            a, b = look.fingers
            wide = math.hypot(a.x - b.x, a.y - b.y)
            if self.pinch:
                self.zoom *= wide / max(1.0, self.pinch)
            self.pinch, dx = wide, 0.0
        else:
            self.pinch = None
        self.zoom = max(0.6, min(1.9, self.zoom * 1.1 ** ctl.wheel))
        turn = 0.35 * dx / pad.scale
        if self.aim is None or ctl.touch:
            self.yaw -= turn
        self.yaw += 110 * dt * ctl.axis(("e",), ("q",))
        a = math.radians(self.yaw)
        ahead, right = (math.sin(a), math.cos(a)), (-math.cos(a), math.sin(a))
        if self.aim is not None and ctl.pads.active:            # the right stick moves where it'll land
            k = 0.02 / pad.scale
            self.aim[0] += (right[0] * dx - ahead[0] * dy) * k
            self.aim[1] += (right[1] * dx - ahead[1] * dy) * k
        sx, sy = stick.value
        mx, my = sx + ctl.axis(("a", "left"), ("d", "right")), -sy + ctl.axis(("s", "down"), ("w", "up"))
        n = max(1.0, math.hypot(mx, my))
        mx, my = mx / n, my / n
        if walk_btn.pressed or "c" in tapped:
            self.upright = not self.upright
        gait = "run" if run_btn.held or ctl.down("shift_l", "shift_r") else "walk" if self.upright else "sneak"
        return (right[0] * mx + ahead[0] * my, right[1] * mx + ahead[1] * my), gait, \
            use_btn.held or ctl.down("f", "space")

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
            if str(k + 1) in tapped and self.choose(name=name) and self.aim is None:
                self.take_aim()
        if next_btn.pressed or "tab" in tapped:
            self.choose(1)
        press = throw_btn.pressed or "g" in tapped
        if self.aim is None:
            if press or ctl.mouse and ctl.tap(3):
                self.take_aim()
            touched.clear()
            return False
        if ctl.mouse and not ctl.pads.active:
            self.aim = self.floor_at(f, *ctl.pointer) or self.aim
        reach, d = S.GADGETS[self.hand]["reach"], math.hypot(self.aim[0] - y.x, self.aim[1] - y.z)
        if d > reach:
            self.aim = [y.x + (self.aim[0] - y.x) * reach / d, y.z + (self.aim[1] - y.z) * reach / d]
        at = self.floor_at(f, *touched[-1]) if touched and ctl.touch else None
        touched.clear()
        if use_btn.pressed or "f" in tapped or "space" in tapped or ctl.mouse and ctl.tap(3) or m.hidden:
            self.aim, self.spent = None, True
            return True
        if at is not None or press or ctl.mouse and ctl.tap(1):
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
                    self.settle()
                else:
                    self.state = "caught"

    def settle(self):
        """The job's over, one way or another: what it was worth."""
        m, a = self.m, self.firm
        self.result = q = a.settle(m)
        if q["won"]:
            BADGES.unlock("first")
            if q["unseen"]:
                BADGES.unlock("ghost")
            if q["gentle"]:
                BADGES.add("gentle")
            if self.slipped:
                BADGES.unlock("whisker")
            if m.friend is not None:
                BADGES.unlock("papa")
            BADGES.best("back", a.count["returned"])
            if all(a.stars.get(j["key"]) == 3 for j in S.JOBS):
                BADGES.unlock("stars")
            if q["crowned"]:
                BADGES.unlock("crown")
        self.state = "result"
        self.save()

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
                BADGES.add("coin")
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
                BADGES.unlock("dog")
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
            BADGES.add("pick")
            rumble.play("tick")
        elif kind == "stow":
            BADGES.add("stow")
        elif kind == "locked":
            self.speak(kind)
            self.say({"key": "Locked: hold use to pick it.", "card": "It wants a card. Somebody here has one."}.get(
                e["lock"], "Not that way: there's no getting out until the job's done."))
        elif kind == "console":
            self.say("The cameras and beams are off.")
        elif kind == "fuse":
            self.say("The hall goes dark." if not e["on"] else "Let there be light.")
        elif kind == "wait":
            self.say("Wait for your father.")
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

    # -- the shop, as it's drawn

    def draw_shop(self, f, dt):
        scene.clear((0.05, 0.045, 0.06, 1))
        r = procgen.renderer()
        a = 0.35 + 0.06 * math.sin(self.t * 0.2)
        side = 0.0 if self.tall else 1.5
        self.cam.target = (side * 1.15, -0.55 if self.tall else 0.9, -0.6)
        far = 7.6 if self.tall else 6.6
        self.cam.position = (math.sin(a) * far + side * 0.8, 2.9, math.cos(a) * far - 0.6)
        lights = procgen.Lights(sun=(0.16, 0.18, 0.28), ambient=(0.20, 0.19, 0.25))
        lights.points = [((-1.0, 1.9, 0.6), (1.7, 1.2, 0.65), 7.0), ((2.4, 1.7, -1.0), (1.0, 0.7, 0.4), 5.0)]
        r.begin(self.cam, f, lights, cull=False)
        slab = self.slab()
        r.draw(slab, scene.translate(0, -0.05, 0) @ scene.scale(9.0, 0.1, 6.0), None, (0.36, 0.24, 0.16, 1))
        r.draw(slab, scene.translate(0, 1.4, -2.75) @ scene.scale(9.0, 2.9, 0.1), None, (0.33, 0.38, 0.36, 1))
        r.draw(slab, scene.translate(0.3, 0.012, 0.2) @ scene.scale(4.0, 0.02, 2.6), None, (0.42, 0.16, 0.15, 1))
        r.draw(slab, scene.translate(0.15, 1.42, -2.55) @ scene.scale(2.9, 0.06, 0.34), None, (0.42, 0.28, 0.18, 1))
        for (q, _, _), (x, y, z, turn) in self.shop:
            q.draw(r, procgen.yaw_matrix(x, y, z, turn))
        you = self.people.get("shop") or self.people.setdefault("shop", Person("you"))
        you.step(dt, "idle")
        you.draw(r, 0.5, 0.5, 15)
        if "jail" in self.firm.stars:
            papa = self.people.setdefault("papa", Person("papa"))
            papa.step(dt, "idle")
            papa.draw(r, 1.7, -0.4, -20)
        k = 0                                                   # what's waiting for its owner, on the shelf
        for q in S.JOBS:
            for t in q["tasks"] if q["key"] in self.firm.stars else ():
                if t.get("item") and k < 14:
                    self.item(r, t["item"], -1.15 + 0.2 * k, 1.44, -2.55, 1.2)
                    k += 1

    def slab(self):
        if not hasattr(self, "_slab"):
            self._slab = scene.Mesh.cube()
        return self._slab

    # -- what's written over it

    def hud(self, f):
        m, y, dl = self.m, self.m.you, imgui.get_background_draw_list()
        k = pad.scale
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
        hud.text(dl, (x, top), (190, 200, 215), found, 13 * k)
        self.seen_meter(dl, w / 2, 20 * k, k)
        if m.alarm > 0:
            hud.text(dl, (w / 2, 46 * k), (255, 100, 80), f"ALARM {math.ceil(m.alarm)}", 17 * k, centre=True)
        if self.msg_t > 0:
            hud.text(dl, (w / 2, h * 0.2), (246, 240, 220), self.msg, 17 * k, centre=True,
                     alpha=min(1.0, self.msg_t * 2))
        got, base = m.target(), h * (0.60 if self.tall else 0.70)
        if self.aim is not None:
            how = "tap where, or THROW" if ctl.touch else "click" if ctl.mouse and not ctl.pads.active else \
                ctl.prompt("@throw", "G", "THROW")
            hud.text(dl, (w / 2, base), (190, 250, 200),
                     f"{S.GADGETS[self.hand]['title']}: {how}   ({ctl.prompt('@use', 'F', 'USE')}: never mind)", 15 * k,
                     centre=True)
        elif got is not None and not m.over:
            words = f"{'Hold ' if got[3] else ''}{ctl.prompt('@use', 'F', 'USE')}: {got[2]}"
            hud.text(dl, (w / 2, base), (240, 244, 236), words, 16 * k, centre=True)
            if y.busy is not None and y.busy[3] > 0:
                hud.bar(dl, (w / 2 - 70 * k, base + 14 * k, w / 2 + 70 * k, base + 22 * k), y.busy[2] / y.busy[3],
                        colour=(140, 220, 150))
        if not ctl.touch:
            n = m.kit.get(self.hand, 0)
            hud.text(dl, (12 * k, h - 24 * k), (225, 225, 215), f"{S.GADGETS[self.hand]['title']} x{n}", 15 * k)
        self.buttons(dl, k, got)
        self.radio.draw(f, (w / 2, h * (0.26 if ctl.touch else 0.80)),      # (the bottom's for thumbs)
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
        if not ctl.touch:
            return
        dark = (22, 28, 44)
        if stick.fingers:
            c, (sx, sy), r = stick.center, stick.value, stick.radius_px
        else:
            x0, y0, x1, y1 = stick.rect()
            c, (sx, sy), r = ((x0 + x1) / 2, y0 + (y1 - y0) * 0.62), (0.0, 0.0), stick.radius_px
        dl.add_circle(c, r, hud.col((230, 235, 235), 0.35), 40, 2.0)
        dl.add_circle_filled((c[0] + sx * r, c[1] + sy * r), r * 0.42, hud.col((230, 235, 235), 0.35))
        n = self.m.kit.get(self.hand, 0)
        for btn, label, col in ((use_btn, "CANCEL" if self.aim is not None else "USE", (40, 120, 70) if got else dark),
                                (throw_btn, "THROW", (120, 95, 30) if n else dark),
                                (next_btn, f"{SHORT[self.hand]} {n}", dark), (run_btn, "RUN", (110, 50, 45)),
                                (walk_btn, "CREEP" if self.upright else "UPRIGHT", dark), (menu_btn, "MENU", dark)):
            x0, y0, x1, y1 = btn.rect()
            c, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.46
            dl.add_circle_filled(c, r, hud.col(col, 0.85 if btn.held else 0.6))
            hud.text(dl, c, (244, 244, 236), label, min(14 * k, r * 3.0 / max(4, len(label))), centre=True)

    # -- the menus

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
        imgui.text("The night watch:")
        for name, q in S.LEVELS.items():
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
        controls.option(ctl)

    def title(self, f):
        self.window(f, "Quietfoot & Daughter")
        imgui.text_wrapped("Things taken back for their owners. Discreet, reasonable, and never here when you knock.")
        pick = saves.menu(self.slot, "Open the shop")
        if pick == "continue":
            d = self.slot.read()
            if d is not None:
                self.opt.update(d.get("opt", {}))
                self.begin(S.Agency.from_dict(d["firm"]))
        elif pick == "new":
            self.begin(S.Agency(random.randrange(1, 100000)))
        self.options()
        BADGES.menu()
        imgui.end()

    def shop_window(self, f):
        a = self.firm
        title = f"Night {a.nights + 1}    {a.money:,} crowns###shop"
        if self.tall:
            self.window(f, title, f.width - 12, 0.5, 1.0, f.height * 0.60)
        else:
            self.window(f, title, max(380, f.width * 0.48), 1.0, 0.5, f.height - 12)
        if imgui.begin_tab_bar("shop"):
            for name, page in (("Letters", self.page_jobs), ("Satchel", self.page_satchel), ("Again", self.page_again),
                               ("Options", self.page_options)):
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, 0))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def letter(self, job, n, again=False):
        """A job as it's offered: a button, and what the letter says."""
        stars = self.firm.stars.get(job.get("key"), 0)
        place = job["place"][0].upper() + job["place"][1:]
        family = "The family's own: " if job.get("key") and not again else ""
        if imgui.button(f"{family}{job['title']}   {'*' * stars}###job{n}", (-1, 42)):
            procgen.play("ui_confirm", 0.4)
            self.take(job)
        self.note(f"{job['client']}. {place}. {job['pay'] // (4 if again else 1):,} crowns.",
                  (0.95, 0.85, 0.6, 1))
        self.note(job["about"])
        folk = {}
        for kind in job["guards"]:
            folk[kind] = folk.get(kind, 0) + 1
        who = ", ".join(S.PEOPLE[q]["title"].lower() + (f" x{c}" if c > 1 else "") for q, c in folk.items())
        eyes = job.get("cameras", 0)
        self.note(f"About: {who}" + (f"; cameras: {eyes}" if eyes else "") + ("; beams" if job.get("beams") else ""))
        imgui.separator()

    def page_jobs(self, f):
        for n, job in enumerate(self.jobs):
            self.letter(job, n)

    def page_again(self, f):
        jobs = self.firm.again()
        if not jobs:
            self.note("Jobs you've done can be done better: one star for getting out, one for nobody knowing, one for "
                      "every little thing.")
        for n, job in enumerate(jobs):
            self.letter(job, 100 + n, True)

    def page_satchel(self, f):
        a = self.firm
        imgui.text("In the satchel")
        for name, q in S.GADGETS.items():
            n, room = a.kit.get(name, 0), a.room(name)
            self.buy(name, f"{q['title']}  {n}/{room}: {q['price']}", q, n < room)
        imgui.separator()
        imgui.text("For keeps")
        for name, q in S.UPGRADES.items():
            if name in a.upgrades:
                imgui.text_colored((0.6, 0.9, 0.65, 1), f"{q['title']}: yours")
                self.note(q["about"])
            else:
                self.buy(name, f"{q['title']}: {q['price']}", q, True)

    def buy(self, name, label, q, room):
        a = self.firm
        imgui.begin_disabled(not room or a.money < q["price"])
        if imgui.button(f"{label}###buy_{name}", (240, 34)) and a.buy(name):
            procgen.play("coin", 0.5)
            self.save()
        imgui.end_disabled()
        self.note(q["about"])

    def page_options(self, f):
        self.options()
        c = self.firm.count
        imgui.text_wrapped(f"Jobs done: {c['jobs']}, {c['ghosts']} of them without a trace. Things given back: "
                           f"{c['returned']}. People put to sleep: {c['slept']}.")
        self.note("The shop is saved after every job and every purchase.")
        if imgui.button("Shut up shop", (-1, 40)):
            self.save()
            self.quiet()
            self.state = "title"

    def pause(self, f):
        self.window(f, self.job["title"])
        imgui.text_wrapped(self.job["about"])
        go = imgui.button("Back to it", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in tapped:
            self.state = "play"
            look.take()
        self.options()
        if imgui.button("Start the job again", (-1, 36)):
            self.back(True)
        if imgui.button("Give it up and go home", (-1, 36)):
            self.give_up()
        imgui.end()

    def back(self, start=False):
        """To the last quiet moment, or the door."""
        self.m.retry(start)
        self.m.pop_events()
        self.state = "play"
        self.settle_in()

    def give_up(self):
        self.m.won, self.m.over, self.m.reason = False, True, "Another night, perhaps."
        self.settle()

    def caught(self, f):
        self.window(f, "Caught", 400)
        self.note(self.m.reason, (1, 0.6, 0.5, 1))
        go = imgui.button("Back to the last quiet moment", (-1, 46))
        imgui.set_item_default_focus()
        if go:
            self.back()
        if imgui.button("Start the job again", (-1, 38)):
            self.back(True)
        if imgui.button("Give it up and go home", (-1, 38)):
            self.give_up()
        imgui.end()

    def result_window(self, f):
        q = self.result
        self.window(f, self.job["title"] + "###result", 420)
        if q["won"]:
            imgui.text_colored((1, 0.85, 0.4, 1), "Done   " + "*" * q["stars"])
            imgui.text_wrapped(q["reason"])
            for label, n in (("Pay", q["pay"]), ("For nobody ever knowing", q["bonus"]), ("From grateful owners",
                                                                                          q["extra"])):
                if n:
                    imgui.text(f"{label}: {n:,}")
            self.note(("Nobody saw a thing. " if q["unseen"] else "They'll be talking about it. ")
                      + ("Every little thing found. " if q["all"] else "Some little things are still there. ")
                      + f"It took {int(q['time'] // 60)}:{int(q['time'] % 60):02d}.")
            if q["crowned"]:
                imgui.text_wrapped("Crake is selling up, and the shop has never had so many letters. Papa has put the "
                                   "kettle on. There's always somebody else who wants something back.")
        else:
            imgui.text_colored((1, 0.6, 0.5, 1), q["reason"])
        on = imgui.button("Back to the shop", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.load(self.open_up(), self.home, "Home again")
        imgui.end()

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        playing = self.state == "play"
        self.tall = f.width < f.height
        for btn, area in (TALL if self.tall else WIDE).items():
            btn.area = area
        ctl.update(playing=playing)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.05, 0.055, 0.08, 1))
                ctl.end_frame()
                return
            self.then()
        was = self.state
        if playing and self.state == "play":
            if "escape" in tapped or "p" in tapped or menu_btn.pressed:
                self.state = "pause"
                rumble.stop()
            else:
                self.play(f, dt)
        self.radio.update(dt)
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.6)
        if self.tune is not None:
            self.tune.update(dt) if isinstance(self.tune, procgen.AdaptiveMusic) else self.tune.update()
        at_work = self.state in ("play", "pause", "caught", "result") and self.house is not None
        if at_work:
            live = dt if self.state == "play" else 0.0
            self.fx.step(live)
            self.draw_house(f, live)
        elif self.state == "shop":
            self.draw_shop(f, dt)
        else:
            scene.clear((0.05, 0.055, 0.08, 1))
        ui.new_frame(f)
        if self.state == "play":
            self.hud(f)
        if self.fade > 0 and (at_work or self.state == "shop"):
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((8, 9, 14), self.fade))
        if was == self.state:                                   # (a key opens or shuts one menu)
            {"title": self.title, "shop": self.shop_window, "pause": self.pause, "caught": self.caught,
             "result": self.result_window}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


game = Game()
gl.run(view, game.draw)
