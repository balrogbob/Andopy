"""The hollow world in a space sim's picture and pages (rules: procibattle.hollow).

    Hollow        # for a cosmos_view.Picture: its well, its lance, and the land all round when you're inside
    Worldly       # for a cosmos_game.Voyage: waking it, raising a base, the lance, the grey, and the page "World"
"""
import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import planet_view
from procibattle import deepspace as ds, hollow, skirmish
from procibattle.universe import FACTIONS, GOODS

add, sub, mul, size, unit = ds.add, ds.sub, ds.mul, ds.size, ds.unit
WITHIN = dict(sky=(0.46, 0.50, 0.54), ground=(0.24, 0.27, 0.26))  # light comes from everywhere in there
GOLD, RED, FINE = (1.0, 0.8, 0.4, 1.0), (1.0, 0.7, 0.4, 1.0), (0.6, 0.8, 0.65, 1.0)
BRIGHT = (1.0, 0.85, 0.5, 1.0)
KINDS = {"outpost": "Outpost", "refinery": "Refinery", "port": "Port", "yard": "Shipyard", "citadel": "Citadel",
         "factory": "Factory", "town": "Town", "genome": "Genome station", "anchorage": "Asteroid station"}
SKIN = "terran"  # what its inside looks like

_ROUND_FS = """#version 300 es
precision highp float;
in vec3 v_way;
uniform vec3 eye;                        // from the middle; the wall's at 1
uniform highp float room;                // 1 - dot(eye, eye), which is small near it
uniform sampler2D skin;
uniform sampler2D cover;
uniform sampler2D grit;                 // two layers of one block of random numbers
uniform vec3 sun;
uniform vec3 sunlight;
uniform float disc;
uniform float clock;
uniform float dot_;                      // how much a pixel covers, a unit off
out vec4 frag;
vec3 film(vec3 c) {
    c = max(c, 0.0) * 0.5;
    return pow(c * (2.51 * c + 0.03) / (c * (2.43 * c + 0.59) + 0.14), vec3(0.4545));
}
vec3 linear(vec3 c) { return pow(max(c, 0.0), vec3(2.2)); }
""" + planet_view.STAR + """
vec2 round_(vec3 h) {
    return vec2(atan(h.x, h.z) / 6.2831853 + 0.5, asin(clamp(h.y, -1.0, 1.0)) / 3.14159265 + 0.5);
}
float bump(vec3 p) {
    vec3 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    vec2 v = textureLod(grit, (mod(i.xy + vec2(37.0, 17.0) * i.z, 256.0) + f.xy + 0.5) / 256.0, 0.0).rg;
    return mix(v.x, v.y, f.z);
}
float rough(vec3 p, float seen) {        // lumps on lumps, down to what a pixel can show
    float a = 0.5, all_ = 0.0, f = 40.0;
    for (int i = 0; i < 8; i++) {
        float k = 1.0 - smoothstep(0.25, 0.8, seen * f);
        if (k <= 0.0) break;
        all_ += (bump(p * f + float(i) * 7.3) - 0.5) * a * k;
        a *= 0.72;
        f *= 2.17;
    }
    return all_;
}
void main() {
    vec3 way = normalize(v_way);
    highp float b = dot(way, eye);
    highp float t = -b + sqrt(b * b + room);         // to the ground
    vec3 h = normalize(eye + way * t);
    float seen = t * dot_ / max(0.06, dot(way, h));
    float r = rough(h, seen);
    vec3 off = vec3(r, rough(h.zxy + 3.1, seen), r * 0.5);
    vec2 uv = round_(normalize(h + 0.014 * off));
    vec3 land = linear(textureLod(skin, uv, 0.0).rgb);
    float wet = smoothstep(0.0, 0.10, land.b - max(land.r, land.g) * 1.02);
    land *= mix(1.0 + 1.5 * r, 1.0 + 0.25 * r, wet);
    vec3 c = land * sunlight * 1.05;
    float shine = pow(max(0.0, dot(reflect(way, -h), -h)), 90.0);
    c += sunlight * wet * shine * 0.55;
    highp float dd = b * b + room - (1.0 - 0.978 * 0.978);  // clouds, under (that is, over) it
    if (dd > 0.0 && -b + sqrt(dd) > 0.0) {
        highp float u = -b + sqrt(dd);
        vec3 k = normalize(eye + way * u);
        float s = rough(k * 1.3 + 0.4, u * dot_ / max(0.06, dot(way, k)));
        vec2 at = round_(normalize(k + 0.008 * vec3(s, -s, s)));
        float white = textureLod(cover, vec2(at.x + clock * 0.00001, at.y), 0.0).a;
        white = smoothstep(0.12, 0.75, white + white * s * 1.6);
        c = mix(c, sunlight * vec3(0.55, 0.56, 0.57), white * 0.88);
    }
    float air = t * 0.42 + 0.055 / max(0.05, dot(way, h)) * min(1.0, t * 20.0);
    vec3 haze = vec3(0.20, 0.34, 0.50) * dot(sunlight, vec3(0.30));
    c = mix(c, haze, 1.0 - exp(-air * vec3(0.75, 0.95, 1.20)));
    float mu = dot(way, sun);
    float wide = acos(clamp(mu, -1.0, 1.0)) / max(acos(disc), 1e-4);
    if (length(eye) > 1e-6 && dot(way, sun) > 0.0) {
        if (disc < 0.995 && wide < 1.004) c = star_near(way, mu);
        else c += sunlight * ((1.0 - smoothstep(0.94, 1.0, wide)) * 30.0 + 1.2 / (1.0 + wide * wide * 0.35)
                              + 0.05 / (1.0 + wide * 0.25));
    }
    frag = vec4(film(c), 1.0);
}
"""


def _grit():
    """See the shader: green is red, moved to where the layer after it begins."""
    a = np.random.default_rng(7).integers(0, 256, (256, 256), np.uint8)
    b = np.roll(a, (17, -37), (0, 1))  # (a Texture's first row is its top)
    return scene.Texture(np.stack([a, b, a, a], -1), smooth=True, repeat=True, mipmaps=False)


class Hollow:
    """What a Picture has of it."""
    _round = None  # (how wide, its pictures)

    def _skin(self):
        """What the ground in there looks like, in as much detail as has been made."""
        key = ("ball", SKIN, self.system.id * 131 % 9000 + 7, 6000000)
        for w in (2048, 1024, 512) if self.detail > 0.8 else (1024, 512):
            m = self.store.models.get(key + (w, ))
            if m is not None:
                m.used = self.store.now
                if self._round is None or self._round[0] != (key, w):
                    self._round = (key, w), [scene.Texture(p, smooth=True, repeat=True, mipmaps=False)
                                             for p in (m.made[0], m.made[2])]
                break
            self.store.ask(key + (w, ), {512: 0.0, 1024: 2.0}.get(w, 5.0))
        return self._round

    def _land_all_round(self, look):
        """Instead of the stars."""
        g.glDepthMask(True)
        g.glClearColor(0.30, 0.42, 0.50, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        g.glClearColor(0.0, 0.0, 0.0, 1.0)
        some = self._skin()
        if some is None:
            return
        at = np.asarray(look.at, float) / hollow.WALL
        s = planet_view._shared("hollow", lambda: scene.Shader(planet_view._ALL_VS, _ROUND_FS)).use()
        for name, v in (("back", look.back()), ("eye", at), ("room", float(1.0 - at @ at)), ("sun", look.sun),
                        ("sunlight", tuple(c * 2.6 for c in look.colour)), ("disc", math.cos(look.disc)),
                        ("clock", look.time % 3600.0), ("skin", 0), ("cover", 1), ("grit", 2),
                        ("dot_", 2 * math.tan(math.radians(look.fov / 2)) / max(1, look.rect[3]))):
            s.set(name, v)
        planet_view._shared("grit", _grit).bind(2)
        some[1][1].bind(1)
        some[1][0].bind(0)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        planet_view._screen().draw()
        g.glDepthMask(True)
        g.glEnable(g.GL_DEPTH_TEST)
        if (look.view[:3, :3] @ look.sun)[2] < 0 and look.disc < 0.099:
            self.glow.dot(look.sun * 2.0e6, 2.0e6 * look.disc * 7, tuple(0.5 * c for c in look.colour))

    def _well(self, sc, p, M, q, far):
        """Its ring, over the pole or under it; shut till it's woken."""
        h = sc.u.hollow
        shut = p.kind != "gate"
        m = self.store.afield("well_shut" if shut else "well", "league")
        if m is None:
            return
        out = not sc.u.system.inside
        W = M if out else M @ np.diag([1.0, -1.0, -1.0, 1.0])  # (its piers reach to the ground, either side)
        self.outs.append((m.things["body"], W, {"macro": 0.6}))
        if h["lance"] > 0 and out and (l := self.store.afield("lance", "league")) is not None:
            n = 1.0 if h["lance"] >= 1.0 else max(0.05, h["lance"])
            self.outs.append((l.things["body"], M @ np.diag([1.0, 1.0, n, 1.0]), {"macro": 0.6}))
            if h["lance"] >= 1.0 and far < 2.0e5:
                hue = (0.9, 0.35, 0.3) if h["state"] == hollow.GREY else (0.4, 1.0, 0.8)
                k = 0.4 + 0.3 * math.sin(self.time * 2.2)
                self.glow.dot((M @ np.array([0, 0, 2420.0, 1.0]))[:3], 500.0, mul(hue, k * 0.5))
        if shut or far > 9.0e4:
            return
        x, y = M[:3, 0], M[:3, 1]
        for i in range(120):  # what's between you and the other side: light, going round and in
            a = i * 2.39996 - self.time * (0.06 + 0.20 / (1 + i % 5))
            r = skirmish.GATE * 0.97 * math.sqrt((i + 0.5) / 120)
            b = a + 0.45
            one = x * math.cos(a) * r + y * math.sin(a) * r
            two = x * math.cos(b) * r * 0.93 + y * math.sin(b) * r * 0.93
            self.glow.streak(add(q, tuple(one)), add(q, tuple(two)), 10 + r * 0.06,
                             mul((0.30, 0.85, 0.66), 0.28 + 0.2 * math.sin(self.time * 1.4 + i)))


def _tonnes(need):
    return ", ".join(f"{n:g} t of {GOODS[g][0].lower()}" for g, n in need.items())


def _hours(t):
    """Seconds of a voyage, in the hours and days its people have."""
    h = max(0.0, t) / ds.HOUR
    return f"{h / 24:.1f} days" if h >= 48 else f"{h:.0f} hours" if h >= 2 else "an hour"


def _pieces(a, b):
    """A very long beam, in lengths that lap over (a streak of light fades towards its ends), none of them much
    longer than it's far from you."""
    way, long, t, out = unit(sub(b, a)), size(sub(b, a)), 0.0, []
    while t < long and len(out) < 80:
        n = max(400.0, min(size(add(a, way, t)) * 0.35, 4.0e6), long / 60)
        out.append((add(a, way, max(0.0, t - n * 0.6)), add(a, way, min(long, t + n * 1.6))))
        t += n
    return out


class Worldly:
    """What a Voyage has of it."""

    # ------------------------------------------------------------------ in flight
    def _world_use(self, prompt=False):
        """What the use key does at the sealed well: its words (prompt), or whether it did anything."""
        u, sc = self.u, self.sc
        if u.hollow is None or u.hollow["state"] != "asleep" or sc.well_near() is None:
            return "" if prompt else False
        why = u.may_waken()
        if prompt:
            return "open the ring" if not why else f"look at the ring ({why.lower()})"
        if why:
            self.open("World")
        else:
            self.wake_world()
        return True

    def wake_world(self):
        if not self.u.waken():
            self.sound("ui_error", 0.3)
            return False
        self.shake = 0.8
        self.pic.ring(self.sc.rel(self.u.well().at), 9000.0, (0.3, 1.0, 0.75), 4.0)
        self.say("It was never a planet", 5.0)
        self.sound("discovery", 0.7, 0.55)
        self.sound("shield_up", 0.6, 0.4)
        self.did("wake")
        self.save()
        return True

    def _world_lines(self):
        """[(words, colour name)] for the corner."""
        u, h = self.u, self.u.hollow
        if h is None or h["state"] == "asleep":
            return []
        here = u.you.system in (h["system"], h["inside"])
        n = len(u.greys(h["system"], h["inside"]))
        if h["state"] == hollow.GREY:
            return [(f"The grey have your world: {n} of them there", "red")] if here else []
        if n:
            return [(f"The grey: {n} wing{'s' * (n > 1)} at your world", "red")]
        if not here or u.beaten() or not u.allows("grey"):
            return []
        left = h["next"] - u.time
        return [(f"Something's coming: {_hours(left)}", "gold")] if left < ds.DAY else []

    def _world_event(self, e):
        """One of a Scene's events, if it's about this. Whether it was."""
        if e[0] == "world":
            self.pic.arrive(self.sc)
            self.land, self.grounds, self.fade, self.shake = None, {}, 1.0, 1.0
            if self.course and self.course[0] in ("body", "way"):
                self.course = None
            self.sound("warp_in", 0.7, 0.5)
            self.say(f"The whole world's in {self.u.systems[e[1]].name}", 5.0)
            self.did("warp")
            self.did("systems", sum(s.seen for s in self.u.systems))
            return True
        if e[0] == "lance":
            _, a, b, long = e
            if a is None:
                self.sound("thunder", 0.5, 0.5)
                self.shake = max(self.shake, 0.4)
                return True
            hue = (2.2, 0.5, 0.4) if self.u.hollow["state"] == hollow.GREY else (0.6, 2.2, 1.7)
            for p, q in _pieces(a, b):
                far = size(mul(add(p, q), 0.5))
                for r, k in ((60.0, 0.9), (260.0, 0.3)):
                    self.pic.ray(p, q, mul(hue, k), max(r, far * r * 2.5e-5), 2.6)
            self.pic.boom(b, max(800.0, long))
            self.pic.ring(b, max(6000.0, long * 8), hue, 3.0)
            self.shake = 1.0
            self.sound("ray", 0.7, 0.35)
            self.sound("explosion", 0.7, 0.5)
            return True
        return False

    # ------------------------------------------------------------------ the page
    def _world_pages(self):
        h = self.u.hollow
        if h is None or h["state"] == "asleep" and not h.get("told") and self.sc.well_near() is None:
            return []
        return [("World", self.page_world)]

    def page_world(self, f):
        from andopy_gui.maker.cosmos_menu import big, off
        u, h = self.u, self.u.hollow
        s = u.systems[h["system"]]
        name = s.bodies[h["body"]]["name"]
        if h["state"] == "asleep":
            big("A world that rings")
            for line in u.hollow_lines():
                imgui.text_wrapped(line + ".")
            if not (u.well().known or self.sc.well_near()):
                imgui.text_disabled("People talk, and old stones say more than people do.")
                return
            imgui.text_wrapped("The ring over its pole has sockets for energy modules, a great many, and somewhere "
                               "to put a mind.")
            imgui.text(f"It would take {_tonnes(hollow.WAKING)}, in the holds of ships of yours that are there.")
            self._to_the_well()
            why = u.may_waken()
            off(not why)
            if imgui.button("Open the ring") and self.wake_world():
                self.shut()
            imgui.end_disabled()
            if why:
                imgui.text_colored(GOLD, why)
            return
        big(f"{name}, in {s.name}: {hollow.SAYS[h['state']].lower()}", RED if h["state"] == hollow.GREY else BRIGHT)
        self._to_the_well()
        self._world_grey(h)
        if h["state"] == hollow.GREY:
            imgui.text_wrapped("Clear them out of it, inside and out, while you're there, and it's yours again.")
            return
        imgui.separator()
        inside, over = u.in_hollow(), u.on_hollow()
        imgui.text(f"Inside: {len(inside)} of yours, room for {hollow.ROOM}")
        for p in inside + over:
            imgui.bullet_text(p.name + ("" if p in inside else ", outside"))
        imgui.text_disabled("Stations are built inside as they are anywhere: with a construction ship.")
        self._world_base(off)
        imgui.separator()
        self._world_lance(h, big, off)
        imgui.separator()
        big("Going somewhere")
        if any(p.kind == "genome" for p in inside):
            imgui.text_wrapped("With a Genome station inside, the whole world leaps when it does: the Station page.")
        else:
            imgui.text_wrapped("It could be moved. Something inside would have to do the leaping: a station of Genome "
                               "Corp's, say, brought in or built there.")

    def _to_the_well(self):
        if imgui.small_button("Set a course to the well"):
            self.set_course(("place", self.u.well().id))

    def _world_grey(self, h):
        u = self.u
        if not u.allows("grey"):
            return
        n = len(u.greys())
        if u.beaten():
            imgui.text_colored(FINE, "The grey are gone, all of them.")
        elif n:
            imgui.text_colored(RED, f"The grey: {n} wing{'s' *
                                                         (n > 1)} about, {len(u.greys(h['system'], h['inside']))} "
                               "of them here")
        elif h["state"] == "awake":
            most = int(u.hollow_set("waves"))
            word = "Whoever they built this to hide from will have seen it wake" if not h["waves"] else \
                f"Seen off: {h['waves']} of {most}"
            imgui.text_colored(GOLD, f"{word}. {_hours(h['next'] - u.time).capitalize()}, at a guess.")

    def _world_base(self, off):
        """A base on its ground, under you."""
        from procibattle import strongholds
        u, sc = self.u, self.sc
        b = sc.ship.body if self.mode != "foot" and not sc.docked else None
        h = u.hollow
        over = b is not None and u.you.system == h["system"] and sc.space.bodies.index(b) == h["body"] + 1
        way = tuple(map(float, b.inside(sc.ship.n))) if over else None
        why = u.may_raise_base(u.ship if over else None, way)
        off(not why)
        if imgui.button("Put a base down, under you"):
            p = u.raise_base(u.ship, way)
            if p is not None:
                self.note(f"{p.name} is begun")
                self.sound("build_complete", 0.6, 0.7)
                self.save()
        imgui.end_disabled()
        imgui.same_line()
        imgui.text_disabled(f"takes {_tonnes(strongholds.COST)}")
        if why:
            imgui.text_colored(GOLD, "Fly over it first" if not over else why)

    def _world_lance(self, h, big, off):
        u = self.u
        big("The lance")
        if h["lance"] <= 0:
            imgui.text_wrapped("The well is the barrel of something, or was meant to be. Finished, it would destroy "
                               "any ship, station or town in the system it's in with one shot, but for a great city.")
            left = u.lance_lacks()
            for what, n in hollow.LANCE.items():
                got = n - left.get(what, 0.0)
                imgui.text(f"{GOODS[what][0]}: {got:.0f} of {n} t")
                imgui.progress_bar(got / n, (-1, 5), "")
            why = u.may_arm()
            if h.get("arming"):
                imgui.text_disabled("They take what it needs from your stations inside as it comes in.")
                return
            off(not why)
            if imgui.button("Begin on it, out of the stations inside") and u.arm_lance():
                self.sound("arc_weld", 0.5)
            imgui.end_disabled()
            if why:
                imgui.text_colored(GOLD, why)
            return
        if h["lance"] < 1.0:
            left = (1.0 - h["lance"]) * u.hollow_set("building") * ds.DAY
            imgui.text(f"Being built: {left / 60:.0f} minutes")
            imgui.progress_bar(h["lance"], (-1, 6), "")
            return
        some = u.lance_targets()
        wait = max(0.0, h["ready"] - u.time)
        imgui.text(f"Cooling: {wait / 60:.0f} minutes" if wait > 0 else
                   f"Ready. A shot takes {hollow.CHARGE} t of energy modules, out of the stations inside.")
        if not some:
            imgui.text_disabled("There's nothing in this system to point it at.")
        if self.aimed is not None and not any(t[0] == self.aimed for t in some):
            self.aimed = None
        for what, name, whose, kind in some[:60]:
            imgui.push_id(f"{what[0]}{what[1]}")
            word = KINDS.get(kind) or ds.called(kind).capitalize()
            of = f", {FACTIONS[whose]['name']}" if whose in FACTIONS else ""
            if imgui.selectable(f"{name}   {word}{of}", self.aimed == what):
                self.aimed = what
            imgui.pop_id()
        if self.aimed is not None:
            name, whose = next((t[1], t[2]) for t in some if t[0] == self.aimed)
            why = u.may_fire(self.aimed)
            off(not why)
            if imgui.button(f"Fire at {name}"):
                self.fire_lance(self.aimed)
            imgui.end_disabled()
            if why:
                imgui.text_colored(GOLD, why)
            elif whose not in ("", "reavers", hollow.GREY):
                imgui.text_colored(RED, "There'll be nobody left there, and nobody will forget who did it.")

    aimed = None

    def fire_lance(self, what):
        if not self.u.fire(what):
            self.sound("ui_error", 0.3)
            return False
        self.aimed = None
        self.shut()
        self.did("lance")
        self.save()
        return True


__all__ = ["Hollow", "WITHIN", "Worldly"]
