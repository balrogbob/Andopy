"""A fishing game on the screen: what the fishing maker type (maker/fishing_play.py) and the Willowmere Waters example
share. The rules are procibattle's fishing module; this draws the water (with shaders of its own for the ground, the
water and the sky), the rod and the fish, and takes fingers, keys, the mouse and a gamepad.

    class Bank(bank_view.BankView):
        def save(self): ...                 # something worth saving has happened
        def did(self, what, n=None): ...    # for achievements
        def landed(self, catch): ...        # and kept(catch, coins), happened(event)
        def leaving(self): ...              # ImGui buttons on the options page: ways out

    bank = Bank(view, ctl)                                  # ctl: a controls.Controls; it's bound to PADS
    for part, words in bank.lay_out(career, "pond"): ...    # makes everything (for procgen.Loader)
    bank.arrive()
    if bank.state == "play": bank.play(f, dt)               # each frame
    bank.tick(dt); bank.fx.step(dt); bank.draw_world(f, dt)
    bank.hud(f); bank.curtain(f); bank.windows(f)           # in an ImGui frame
    bank.stop_sounds()
"""
import math
import threading

import numpy as np
from andopy_gui import controls, hud, imgui, procgen, rumble, scene, talk, touch
from andopy_gui.gl import gles as g
from procibattle import fishing as F
from procibattle import voices

# what's on the touch screen, and where
BUTTONS = {"cast": (0.79, 0.62, 1.0, 1.0), "strike": (0.62, 0.76, 0.79, 1.0), "less": (0.0, 0.83, 0.10, 1.0),
           "more": (0.20, 0.83, 0.30, 1.0), "tackle": (0.89, 0.15, 1.0, 0.31), "move": (0.89, 0.31, 1.0, 0.47),
           "bag": (0.91, 0.0, 1.0, 0.14)}
PADS = {"a": ("space", "Cast and wind"), "x": ("e", "Strike"), "lb": ("s", "Shallower"), "rb": ("w", "Deeper"),
        "y": ("q", "Tackle box"), "b": ("r", "Wind straight in"), "left": ("comma", "Move"),
        "right": ("period", "Move"), "start": ("Escape", "Bag")}
# the bank, the land, the land's second colour, the bed, deep water; how fast it darkens; how high trees are reflected
LOOKS = {
    "pond": ((0.30, 0.25, 0.15), (0.25, 0.40, 0.13), (0.38, 0.45, 0.18),
             (0.36, 0.33, 0.20), (0.09, 0.16, 0.09), 0.42, 0.20),
    "river": ((0.52, 0.48, 0.38), (0.24, 0.40, 0.14), (0.36, 0.44, 0.18),
             (0.50, 0.46, 0.36), (0.09, 0.20, 0.17), 0.34, 0.20),
    "lake": ((0.48, 0.44, 0.36), (0.22, 0.36, 0.14), (0.34, 0.40, 0.18),
             (0.42, 0.40, 0.32), (0.04, 0.15, 0.19), 0.28, 0.11),
    "ice": ((0.58, 0.63, 0.70), (0.66, 0.70, 0.77), (0.58, 0.64, 0.74),
             (0.34, 0.36, 0.34), (0.02, 0.07, 0.10), 0.5, 0.10),
    "sea": ((0.78, 0.68, 0.48), (0.84, 0.76, 0.56), (0.42, 0.50, 0.24),
             (0.70, 0.62, 0.44), (0.02, 0.19, 0.26), 0.24, 0.0)}
AMBIENT = {"pond": "amb_forest", "river": "amb_river", "lake": "amb_wind", "ice": "amb_wind", "sea": "amb_sea"}
WEATHER_NAMES = {"clear": "clear", "cloud": "cloudy", "rain": "rain"}
PARTS = [("Dawn", 5.5), ("Noon", 11.5), ("Dusk", 18.0), ("Night", 22.0)]
SAYS = {
    "wait": ["Quiet, now. Let it come to you.", "Half of fishing is sitting still.", "Watch the float, not the sky."],
    "nibble": ["It's only tasting. Wait for it.", "Not yet, not yet...", "Let it take it."],
    "bite": ["Now! Strike!", "It's under! Strike!"],
    "early": ["Too soon! It only wanted a taste.", "Patience, love. Wait till it goes under."],
    "late": ["Ah, it's spat it out.", "You've to be quicker than that."],
    "big": ["That's a good fish! Let it run!", "Mind your line! It's a heavy one!"],
    "run": ["Off it goes! Give it line!", "Let it run, then wind."],
    "snap": ["Snapped! You held on too hard.", "Gone, and your hook with it."],
    "slip": ["It's thrown the hook. Keep the line tight.", "Too slack! It's away."],
    "caught": ["Well fished!", "There's supper.", "Oh, that's a bonny one."],
    "new": ["I've not seen you with one of those before!", "That's one for the journal!"],
    "record": ["That's your biggest yet!", "Bigger than the last! Write it down!"],
    "legend": ["I never thought I'd see it out of the water. Never!"],
    "back": ["Off you go, my lovely.", "It'll remember you kindly."],
    "opened": ["They're talking about you. There's new water open to you."],
    "won": ["First! I knew it! I told them!"], "lost": ["There's always the next match."],
    "night": ["Dark, now. This is when the catfish come out."], "rain": ["Rain on the water. They'll be bold today."]}
MOODS = {"snap": "sad", "slip": "sad", "bite": "happy", "new": "happy", "record": "happy", "legend": "happy",
         "won": "happy", "caught": "happy"}
PRIORITY = {"bite": 5, "legend": 5, "won": 5, "opened": 4, "new": 4, "record": 4, "snap": 4, "slip": 4, "big": 3,
            "caught": 3, "early": 3, "late": 3, "lost": 3, "run": 2, "back": 2, "nibble": 1, "night": 1, "rain": 1,
            "wait": 0}


# --------------------------------------------------------------------------- the ground, the water and the sky

LAND_VS = """#version 300 es
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
uniform mat4 view, projection;
out highp vec3 v_world;
out vec3 v_normal;
out highp vec2 v_uv;
void main() {
    v_world = position;
    v_normal = normal;
    v_uv = uv;
    gl_Position = projection * view * vec4(position, 1.0);
}
"""

GROUND_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in vec3 v_normal;
uniform sampler2D noise;
uniform vec3 shore, land, land2, bed, deep;
uniform float dark, time, white;
uniform vec3 light_dir, light_color, ambient, fog_color, eye;
uniform float fog_near, fog_far;
out vec4 frag;
void main() {
    vec2 p = v_world.xz;
    float y = v_world.y, far = distance(eye, v_world);
    float fine = clamp(1.0 - far / 45.0, 0.0, 1.0);
    vec3 n1 = texture(noise, p * 0.31).rgb, n2 = texture(noise, p * 0.043).rgb, n3 = texture(noise, p * 0.0091).rgb;
    float blade = (texture(noise, p * 1.9).b + texture(noise, p.yx * 0.83).b - 1.0) * clamp(1.3 - far / 14.0, 0.0, 1.0);
    vec3 grass = mix(land, land2, clamp(n2.r * 1.5 - 0.35 + (n3.g - 0.5) * 0.8, 0.0, 1.0));
    grass *= (0.82 + 0.3 * n2.g) * (1.0 + (n1.r - 0.5) * 0.55 * (0.35 + 0.65 * fine));
    grass *= 1.0 + blade * (0.8 - 0.6 * white);
    vec3 bank = shore * (0.85 + 0.3 * n1.g) * (1.0 + (n1.b - 0.5) * 0.4);
    vec3 c = mix(bank, grass, smoothstep(0.16, 0.34, y + (n2.b - 0.5) * 0.28 + (n1.r - 0.5) * 0.08));
    vec3 mud = bed * (0.7 + 0.5 * n2.g) * (1.0 + (n1.r - 0.5) * 0.8);
    c = mix(mud, c, smoothstep(-0.30, 0.02, y));
    c *= mix(0.62, 1.0, max(white, smoothstep(0.02, 0.13, y)));                    // wet at the edge
    vec3 n = normalize(v_normal);
    n.xz += (n1.rg - 0.5) * 0.35 * fine;
    float sun = max(dot(normalize(n), normalize(-light_dir)), 0.0);
    vec3 rgb = c * (ambient + light_color * sun);
    if (y < 0.0) {                                                                 // down through the water
        float a = texture(noise, p * 0.21 + time * vec2(0.021, 0.013)).r;
        float b = texture(noise, p * 0.23 - time * vec2(0.017, 0.022)).r;
        float net = smoothstep(0.10, 0.0, abs(a - b)) * smoothstep(0.0, -0.25, y);
        rgb *= 1.0 + 1.4 * net * exp(y * 0.9) * max(-light_dir.y, 0.0);
        float way = -y * (1.0 + 0.35 / max(0.3, abs(normalize(eye - v_world).y)));
        rgb = mix(deep * (ambient + light_color * 0.7), rgb, exp(-way * dark));
    }
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    frag = vec4(mix(rgb, fog_color, fog * fog), 1.0);
}
"""

SKY_AT = """
uniform sampler2D sky_a, sky_b;
uniform float sky_k;
vec3 sky_at(vec3 d) {
    vec2 at = vec2(atan(d.x, -d.z) / 6.2831853 + 0.5, 1.0 - acos(clamp(d.y, -1.0, 1.0)) / 3.1415927);
    return mix(textureLod(sky_a, at, 0.0).rgb, textureLod(sky_b, at, 0.0).rgb, sky_k);
}
"""

WATER_FS = """#version 300 es
precision highp float;
in highp vec3 v_world;
in highp vec2 v_uv;          // how deep it is here
uniform sampler2D noise;
uniform vec3 light_dir, light_color, ambient, fog_color, eye, deep;
uniform float fog_near, fog_far, time, rough, ice, trees, rain;
uniform vec2 flow;
uniform vec3 holes[3];
out vec4 frag;
""" + SKY_AT + """
float wave(vec2 p) {
    return texture(noise, p * 0.043 + time * vec2(0.010, 0.007)).r * 0.9
         + texture(noise, p.yx * 0.091 - time * vec2(0.013, 0.017)).g * 0.45
         + texture(noise, p * 0.31 + time * vec2(-0.03, 0.041)).b * (0.10 + 0.25 * rain);
}
void main() {
    vec2 p = v_world.xz - flow * time;
    float far = distance(eye, v_world), depth = v_uv.x;
    vec3 v = normalize(eye - v_world);
    float fog = clamp((far - fog_near) / max(fog_far - fog_near, 0.001), 0.0, 1.0);
    if (ice > 0.5) {
        float rim = 1.0;
        for (int k = 0; k < 3; k++) rim = min(rim, distance(v_world.xz, holes[k].xy) - holes[k].z);
        if (rim < 0.0) discard;
        p = v_world.xz;
        vec3 n2 = texture(noise, p * 0.037).rgb, n1 = texture(noise, p * 0.23).rgb;
        float fine = clamp(1.0 - far / 60.0, 0.0, 1.0);
        float crack = smoothstep(0.022, 0.0, abs(n2.r - 0.5)) * 0.6
                    + smoothstep(0.014, 0.0, abs(texture(noise, p * 0.09).g - 0.5)) * 0.4;
        vec3 c = mix(vec3(0.25, 0.42, 0.52), vec3(0.38, 0.54, 0.63), n1.r) * (1.0 - 0.25 * smoothstep(1.0, 5.0, depth));
        c = mix(c, vec3(0.62, 0.74, 0.80), crack * fine);
        float snow = smoothstep(0.46, 0.60, n2.g + (n1.g - 0.5) * 0.25);
        c = mix(c, vec3(0.66, 0.70, 0.77) * (0.90 + 0.16 * n1.b), max(snow, smoothstep(0.55, 0.1, depth)));
        c = mix(vec3(0.40, 0.55, 0.64), c, smoothstep(0.0, 0.10, rim));
        vec3 rgb = c * (ambient + light_color * max(-light_dir.y, 0.0));
        float f = 0.04 + 0.6 * pow(1.0 - max(v.y, 0.0), 5.0);
        rgb = mix(rgb, sky_at(reflect(-v, vec3(0.0, 1.0, 0.0))), f * (1.0 - snow));
        frag = vec4(mix(rgb, fog_color, fog * fog), 1.0);
        return;
    }
    float e = 0.12 + far * 0.010;
    float h = wave(p);
    vec2 d = vec2(wave(p + vec2(e, 0.0)) - h, wave(p + vec2(0.0, e)) - h) / e;
    vec3 n = normalize(vec3(-d.x * rough, 1.0, -d.y * rough));
    vec3 r = reflect(-v, n);
    r.y = abs(r.y);
    vec3 sky = sky_at(normalize(r));
    float az = atan(r.x, r.z);
    float tops = texture(noise, vec2(az * 0.9, 0.31)).r * 0.9 + texture(noise, vec2(az * 5.0, 0.7)).b * 0.5;
    float line = trees * (0.30 + tops);
    vec3 wood = vec3(0.09, 0.13, 0.06) * (ambient * 1.6 + light_color * 0.55);
    sky = mix(sky, wood, trees > 0.0 ? smoothstep(line + 0.02, line - 0.02, r.y) * 0.9 : 0.0);
    float fres = 0.03 + 0.97 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
    vec3 body = deep * (ambient + light_color * 0.7) * 1.15;
    float murk = clamp(0.03 + depth * 0.04, 0.0, 0.25);
    float a = clamp(fres + murk, 0.0, 1.0);
    vec3 rgb = (sky * fres + body * murk) / max(a, 0.001);
    float glint = pow(max(dot(r, normalize(-light_dir)), 0.0), 260.0) * 1.8;
    rgb += light_color * glint;
    float lap = texture(noise, p * 0.4 + time * 0.03).r + 0.15 * sin(time * 0.9 + depth * 30.0);
    float foam = smoothstep(0.16, 0.0, depth) * smoothstep(0.42, 0.62, lap);
    if (trees <= 0.0) {                                                             // the sea's small breakers
        float w = sin(depth * 5.5 + time * 1.1 + texture(noise, p * 0.03).r * 7.0);
        foam = max(foam, smoothstep(0.75, 0.98, w) * smoothstep(1.5, 0.3, depth) * (0.4 + texture(noise, p * 0.5).g));
    }
    rgb = mix(rgb, vec3(0.95) * (ambient + light_color * 0.8), foam * 0.75);
    a = max(max(a, foam * 0.75), min(1.0, glint)) * smoothstep(-0.02, 0.05, depth);
    frag = vec4(mix(rgb, fog_color, fog * fog), max(a, fog * fog));
}
"""

SKY_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform mat4 view_rot, projection;
out vec3 v_dir;
void main() {
    v_dir = position;
    gl_Position = (projection * view_rot * vec4(position, 1.0)).xyww;
}
"""

SKY_FS = """#version 300 es
precision highp float;
in vec3 v_dir;
out vec4 frag;
""" + SKY_AT + """
void main() { frag = vec4(sky_at(normalize(v_dir)), 1.0); }
"""


def noise_picture(n=256):
    """Three tiling grey noises, as a picture's red, green and blue."""
    rng = np.random.default_rng(3)
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]) * n
    out = np.zeros((n, n, 3), np.float32)
    for k, low in enumerate((2.0, 4.0, 14.0)):
        spec = np.fft.fft2(rng.standard_normal((n, n))) / np.maximum(f, low) ** (1.15 if k < 2 else 0.7)
        spec[0, 0] = 0
        x = np.fft.ifft2(spec).real
        out[..., k] = np.clip(0.5 + x / (4.2 * x.std()), 0, 1)
    return out


def sky_name(hour, weather):
    if hour < 4.8 or hour >= 20.8:
        return "night"
    if weather != "clear":
        return "overcast"
    return "dawn" if hour < 7.8 else "dusk" if hour >= 17.6 else "day"


class Heavens:
    """The sky as the day goes: each kind is painted on a worker thread as it's needed, and one fades into the next."""

    def __init__(self, name):
        self.made = {name: procgen.Sky(name, 4)}
        self.a = self.b = name
        self.k, self.busy, self.tex = 0.0, None, {}
        self.shader, self.cube = scene.Shader(SKY_VS, SKY_FS), scene.Mesh.cube(2.0)

    def _paint(self, name):
        self.made[name] = procgen.Sky(name, 4)
        self.busy = None

    def step(self, dt, name):
        if self.a == self.b and name != self.b:
            if name in self.made:
                self.b, self.k = name, 0.0
            elif self.busy is None:
                self.busy = threading.Thread(target=self._paint, args=(name,), daemon=True)
                self.busy.start()
        elif self.a != self.b:
            self.k += dt / 7.0
            if self.k >= 1.0:
                self.a, self.k = self.b, 0.0

    def cut(self, name):
        """This sky at once."""
        if name not in self.made:
            self.made[name] = procgen.Sky(name, 4)
        self.a, self.b, self.k = name, name, 0.0

    def lights(self):
        a, b = (self.made[n].apply(procgen.Lights()) for n in (self.a, self.b))
        for name in ("sun_dir", "sun", "ambient", "fog"):
            setattr(a, name, tuple(p + (q - p) * self.k for p, q in zip(getattr(a, name), getattr(b, name))))
        return a

    def bind(self, shader, unit):
        for i, n in enumerate((self.a, self.b)):
            if n not in self.tex:
                self.tex[n] = scene.Texture(self.made[n].pixels, mipmaps=False)
            self.tex[n].bind(unit + i)
            shader.set("sky_a" if i == 0 else "sky_b", unit + i)
        shader.set("sky_k", self.k)

    def draw(self, r):
        s = self.shader.use()
        rot = np.array(r.camera.view_matrix(), np.float32)
        rot[:3, 3] = 0
        s.set("view_rot", rot)
        s.set("projection", r.camera.projection_matrix(r.aspect))
        self.bind(s, 0)
        g.glDepthMask(False)
        g.glDepthFunc(g.GL_LEQUAL)
        g.glDisable(g.GL_CULL_FACE)
        self.cube.draw()
        g.glDepthFunc(g.GL_LESS)
        g.glDepthMask(True)
        r.resume()


class Shore:
    """A water's ground and its surface: the rules' own grid of heights, going on past its edges into the haze."""

    ground = surface = noise = None

    def __init__(self, water):
        self.water, self.look = water, LOOKS[water.kind]
        H = water.H.astype(np.float64)
        xs, zs = water.x0 + np.arange(water.nx) * F.CELL, water.z0 + np.arange(water.nz) * F.CELL
        for d in (24.0, 60.0, 130.0, 320.0):
            H = np.pad(H, 1, mode="edge")
            xs, zs = np.concatenate([[xs[0] - d], xs, [xs[-1] + d]]), np.concatenate([[zs[0] - d], zs, [zs[-1] + d]])
            rise = {"sea": 0.01, "pond": 0.03, "river": 0.05}.get(water.kind, 0.09) * d
            for edge in (H[0], H[-1], H[:, 0], H[:, -1]):
                edge[edge > 0] += rise
        X, Z = np.meshgrid(xs, zs)
        gx, gz = np.gradient(H, xs, axis=1), np.gradient(H, zs, axis=0)
        n = np.stack([-gx, np.ones_like(H), -gz], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        h, w = H.shape
        a = (np.arange(h - 1)[:, None] * w + np.arange(w - 1)[None, :]).ravel()
        tris = np.stack([a, a + w + 1, a + 1, a, a + w, a + w + 1], 1).reshape(-1, 3)
        self.mesh = scene.Mesh(np.stack([X, H, Z], -1).reshape(-1, 3), n.reshape(-1, 3), indices=tris)
        flat = H.ravel()
        wet = tris[(flat[tris] < 0.02).any(1)]
        up = np.tile((0.0, 1.0, 0.0), (h * w, 1))
        self.top = scene.Mesh(np.stack([X, np.zeros_like(H), Z], -1).reshape(-1, 3), up,
                              np.stack([-flat, np.zeros_like(flat)], 1), indices=wet)
        if Shore.ground is None:
            Shore.ground = scene.Shader(LAND_VS, GROUND_FS)
            Shore.surface = scene.Shader(LAND_VS, WATER_FS)
            Shore.noise = scene.Texture(noise_picture())

    def _common(self, s, r, t):
        L = r.lights
        for name, v in (("view", r.camera.view_matrix()), ("projection", r.camera.projection_matrix(r.aspect)),
                        ("light_dir", L.sun_dir), ("light_color", L.sun), ("ambient", L.ambient),
                        ("eye", r.camera.position), ("fog_color", L.fog), ("fog_near", L.fog_near),
                        ("fog_far", L.fog_far or 1e9), ("time", t), ("noise", 0), ("deep", self.look[4])):
            s.set(name, v)
        self.noise.bind(0)

    def draw(self, r, t):
        s = self.ground.use()
        self._common(s, r, t)
        for name, v in zip(("shore", "land", "land2", "bed", "deep", "dark"), self.look):
            s.set(name, v)
        s.set("white", 1.0 if self.water.frozen else 0.0)
        self.mesh.draw()
        r.resume()

    def draw_water(self, r, t, heavens, rain):
        s = self.surface.use()
        self._common(s, r, t)
        frozen = self.water.frozen
        s.set("ice", 1.0 if frozen else 0.0)
        s.set("rough", {"pond": 0.07, "river": 0.16, "lake": 0.14, "sea": 0.30}.get(self.water.kind, 0.1) + 0.08 * rain)
        s.set("rain", rain)
        s.set("trees", self.look[6])
        s.set("flow", (self.water.flow_speed, 0.0))
        for k, stand in enumerate(self.water.stands):
            s.set(f"holes[{k}]", (*stand.get("hole", (1e4, 1e4)), 0.32))
        heavens.bind(s, 1)
        if not frozen:
            g.glEnable(g.GL_BLEND)
            g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
            g.glDepthMask(False)
        self.top.draw()
        if not frozen:
            g.glDepthMask(True)
            g.glDisable(g.GL_BLEND)
        r.resume()


def dot_sheet():
    """A soft dot, a ring and a disc, for marks on the water."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    d = np.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)
    out = []
    for a in (np.clip(1 - d, 0, 1) ** 1.2, np.clip(1 - np.abs(d - 0.85) / 0.10, 0, 1), np.clip((0.95 - d) * 10, 0, 1),
              np.ones_like(d)):
        im = np.full((n, n, 4), 255, np.uint8)
        im[..., 3] = (a * 255).astype(np.uint8)
        out.append(im)
    return procgen.SpriteSheet(out)


SOFT, RING, DISC, FULL = range(4)


def click(low, seconds, noise=0.6):
    """A click of the reel, or the plop of a lure."""
    t = np.arange(int(22050 * seconds)) / 22050
    rng = np.random.default_rng(int(low))
    x = np.sin(2 * np.pi * low * t) * np.exp(-t * 6 / seconds) + noise * rng.standard_normal(len(t)) * np.exp(-t * 700)
    return (x / np.abs(x).max() * 14000).astype(np.int16)


def tube(sides=6):
    """A round stick a metre long up +z, a metre in radius, to be scaled."""
    a = np.arange(sides + 1) / sides * math.tau
    ring = np.stack([np.cos(a), np.sin(a), np.zeros_like(a)], 1)
    pts, nor = [], []
    for k in range(sides):
        p, q = ring[k], ring[k + 1]
        up = np.array((0.0, 0.0, 1.0))
        pts += [p, q, q + up, p, q + up, p + up]
        nor += [p, q, q, p, q, p]
    return scene.Mesh(np.array(pts, np.float32), np.array(nor, np.float32), np.full((len(pts), 2), 0.5, np.float32))


def along(at, way, length, thick, spin=(0.0, 1.0, 0.0)):
    """A matrix that lays the tube from a point along a way."""
    side = np.cross(spin, way)
    side /= max(1e-6, np.linalg.norm(side))
    m = np.eye(4, dtype=np.float32)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = side * thick, np.cross(way, side) * thick, way * length, at
    return m


def unit(v):
    return v / max(1e-9, float(np.linalg.norm(v)))


def weigh(kg):
    return f"{kg * 1000:.0f} g" if kg < 1 else f"{kg:.2f} kg" if kg < 20 else f"{kg:.0f} kg"


def clock(hour):
    return f"{int(hour) % 24:02d}:{int(hour * 60) % 60 // 10}0"


# --------------------------------------------------------------------------- the game


# --------------------------------------------------------------------------- the water on the screen

def _add(at, more):
    """A point, and so much further from the water."""
    return at[0], at[1] + more


class BankView:
    """The water on the screen (see the module doc). state: "play", "bag" (its pages are open), "tackle" (the tackle
    box), "card" (a fish just landed, to keep or put back) or "result" (of a match)."""

    WHO = ("Nan Withy", "elder", 5)                     # who's beside you: a name, a voice and its seed
    SAYS = SAYS

    def __init__(self, view, ctl, own=None):
        """ctl: the view's controls.Controls. own(region): called with everything put on the touch layer."""
        self.ctl, self.state = ctl, "play"
        pad, own = touch.layer(view), own or (lambda region: region)
        self.btn = {name: own(pad.button(area, name=name)) for name, area in BUTTONS.items()}
        self.look = own(pad.drag((0.0, 0.0, 1.0, 1.0)))
        # goal: a line under the clock. shop, matches, resting: whether there's any (matches: to enter from the bag)
        self.goal, self.shop, self.matches, self.resting = "", True, True, True
        self.career = self.trip = self.world = self.sounds = self.nan = None
        self.radio = talk.Radio(gap=14.0, priority=PRIORITY)
        self.speak = True
        self.cam = scene.Camera(fov=58, near=0.05, far=700)
        self.t = 0.0
        self.yaw, self.pitch = 0.0, -0.12
        self.charge = None
        self.lean, self.reel = 0.0, 0.0
        self.rod_up, self.rod_side, self.kick, self.flick = 0.6, 0.0, 0.0, 0.0
        self.rings, self.dip, self.under = [], 0.0, 0.0
        self.msg, self.msg_t = "", 0.0
        self.match = None
        self.flags, self.card = [], None
        self.clicks = 0.0
        self.rigs = {}
        self.pictures = {k: procgen.Sheets2D(view="side", ppm=n)
                         for k, n in (("fishing/fish", 220), ("coast/fish", 80))}
        self.tune = self.amb = None
        self.fade, self.rain = 0.0, 0.0
        self.stand = 0
        self.tab = None
        self.news = []

    # -- what a game says

    def did(self, what, n=None):
        """Something worth an award: "first", "stars", "sea", "top", "night", "match", "waters", "asked" and "back"
        (each time), or with a name, "kinds" and "legends"."""

    def happened(self, e):
        """One of the outing's events, once it's been seen to."""

    def landed(self, catch):
        """A fish is out of the water."""

    def kept(self, catch, coins):
        """And has been kept: for so many coins (None: it was put back)."""

    def save(self):
        """A good moment to save."""

    def leaving(self):
        """Buttons for the options page: ways out."""

    def water(self, kind):
        """The water to go to."""
        return self.career.water(kind)

    def visit(self, kind, stand=0):
        """Another water was chosen from the bag: lay it out, and arrive()."""

    def weather(self):
        return self.career.weather

    # -- coming to a water

    def lay_out(self, career, kind, stand=0):
        """Makes everything at a water: a generator, for procgen.Loader. Then arrive()."""
        self.stop_sounds()
        self.career, self.kind, self.stand, self.match = career, kind, stand, None
        if self.nan is None:
            _, voice, seed = self.WHO
            self.nan = voices.Barks(voices.voice(voice, seed), voices.Language(5, style="soft"), self.SAYS, False,
                                    MOODS, 5)
        c = career
        yield 0.0, "Filling the water"
        water = self.water(kind)
        if self.sounds is None:
            self.sheet, self.fx, self.stick = dot_sheet(), procgen.Effects(), tube()
            a = procgen.audio()
            mk = (lambda d: a.Sound.from_samples(d, rate=22050, channels=1)) if a is not None else lambda d: None
            self.sounds = {"click": mk(click(2100, 0.02)), "whirr": mk(click(3300, 0.014, 0.9)),
                           "plop": mk(click(330, 0.12, 0.2)), "bob": mk(click(520, 0.06, 0.1))}
        self.world, self.scenery = Shore(water), []
        yield 0.12, "Painting the sky"
        self.heavens = Heavens(sky_name(c.hour, self.weather()))
        kinds = {}
        for p in water.plants:
            kinds.setdefault((p["asset"], p["variant"], p["seed"] % 2, p["x"] > 0), []).append(p)
        for n, ((asset, variant, seed, _), ps) in enumerate(sorted(kinds.items())):
            yield 0.2 + 0.35 * n / max(1, len(kinds)), "Planting the banks"
            self.scenery.append(procgen.Static.copies(procgen.build(asset, variant, seed), [
                scene.translate(p["x"], p["y"] - (0.05 if variant != "water_lily" else -0.01), p["z"])
                @ scene.rotate_y(p["turn"]) @ scene.scale(p["scale"]) for p in ps]))
        yield 0.55, "Mending the dock"
        self.scenery.append(procgen.Static.merge(self.places(water)))
        yield 0.75, "Tying on a hook"
        for v in ("rod", "fly_rod", "reel", "float", "spoon", "crank", "popper"):
            self.rig("fishing/tackle", v)
        for n, s in enumerate(self.kinds(water)):
            yield 0.78 + 0.03 * n, "Waking the fish"
            self.rig(F.SPECIES[s].asset, F.SPECIES[s].variant)
        for name in ("splash", "ui_click", "coin", "bubble"):
            procgen.sound(name)
        self.falling = procgen.Weather("snow" if kind == "ice" else "rain", box=(24.0, 12.0, 24.0), limit=700)
        self.gulls = self.rig("sail/animal", "seagull") if kind == "sea" else None
        self.new_trip(water)
        yield 1.0, "Ready"

    @staticmethod
    def kinds(water):
        """The kinds of fish there are in a water."""
        return list(dict.fromkeys([*water.stock, *([water.legend[1]] if water.legend else [])]))

    def rig(self, asset, variant):
        k = (asset, variant)
        if k not in self.rigs:
            self.rigs[k] = procgen.Rig(procgen.build(asset, variant, 1))
        return self.rigs[k]

    def places(self, water):
        """The docks and boats you fish from, and what's to be seen across the water."""
        out = []

        def put(asset, variant, x, z, turn=0.0, size=1.0, y=None, **kw):
            y = water.height(x, z) if y is None else y
            out.append((procgen.build(asset, variant, 1, **kw), procgen.yaw_matrix(x, y, z, turn, size)))
        for s in water.stands:
            if s["kind"] in ("dock", "fishing_pier"):
                put("fishing/place", s["kind"], s["x"], s["foot"], y=0.0, length=s["length"])
                put("fishing/tackle", "tackle_box", s["x"] + 0.55, s["z"] - 0.2, 100, y=s["y"])
                put("fishing/tackle", "bucket", s["x"] - 0.6, s["z"] + 0.1, y=s["y"])
            elif s["kind"] == "boat":
                m = procgen.build("fishing/boat", s["boat"], 1)
                out.append((m, procgen.yaw_matrix(s["x"], -m.meta["waterline"], s["z"], 0.0)))
            elif s["kind"] == "hole":
                put("fishing/tackle", "bucket", s["x"] + 0.8, s["z"] + 0.5, y=0.0)
                put("fishing/tackle", "bait_tin", s["x"] - 0.5, s["z"] + 0.6, y=0.0)
        far = lambda x: (x, -water._edge(-x, -1) if water.kind != "river" else water._edge(x, 1))  # noqa: E731
        if water.kind == "pond":
            x, z = far(9.0)
            put("medieval/building", "windmill", x, z + 12, 200)
            x, z = far(-14.0)
            put("medieval/building", "cottage", x, z + 9, 160)
        elif water.kind == "river":
            x, z = far(14.0)
            put("medieval/building", "watermill", x, z + 7.5, 180)
        elif water.kind == "lake":
            put("boats/harbour", "boathouse", *_add(far(22.0), 5.0), 180)
            put("western/building", "cabin", *_add(far(-16.0), 9.0), 165)
        elif water.kind == "ice":
            s = water.stands[0]
            put("fishing/place", "ice_hut", s["x"] - 4.5, s["z"] + 6.0, 150, y=0.0)
            put("norse/building", "boathouse", *_add(far(12.0), 8.0), 180)
        else:
            put("coast/structure", "lighthouse", 88.0, 58.0, 200, y=-1.0, size=1.3)
            put("boats/harbour", "channel_buoy", -20.0, 34.0, y=0.0)
        return out

    def new_trip(self, water=None):
        c = self.career
        self.trip = F.Outing(water or self.trip.water, c.rod, c.lure, c.hour, self.weather(), seed=c.day * 7 + c.served,
                             stand=self.stand)
        self.trip.rig(depth=min(1.2, self.trip.deepest))
        self.settle()

    def settle(self):
        """Eyes front, line in."""
        self.yaw, self.pitch = 0.0, (-0.5 if self.trip.icy else -0.13)
        self.charge, self.rings, self.lean = None, [], 0.0
        self.look.take()

    def arrive(self):
        self.state, self.fade = "play", 1.0
        self.heavens.cut(sky_name(self.trip.hour, self.trip.weather))
        self.stop_sounds()
        self.start_sounds()
        name = self.trip.water.stands[self.stand]["name"]
        self.say(f"{self.trip.water.title}: {name[0].lower() + name[1:]}", 4.0)
        self.talk("rain" if self.trip.weather == "rain" else "night" if sky_name(self.trip.hour, "") == "night"
                  else "wait")

    def start_sounds(self):
        if self.tune is None:
            self.tune = procgen.Music("village", 6, volume=0.10)
        self.amb = procgen.play(AMBIENT[self.kind], 0.3, loop=True)

    def stop_sounds(self):
        self.radio.stop()
        if self.tune is not None:
            self.tune.stop()
        if self.amb is not None:
            self.amb.stop()
        self.tune = self.amb = None

    def say(self, text, seconds=2.5):
        self.msg, self.msg_t = text, seconds

    def talk(self, event):
        self.radio.mode = "speak" if self.speak else "text"
        self.radio.say(self.nan, event, self.WHO[0], PRIORITY[event] >= 4)

    def play_sound(self, name, volume=0.5, pitch=1.0):
        s = self.sounds.get(name)
        if s is not None:
            s.play(volume=max(0.0, min(1.0, volume)), pitch=pitch)

    # -- fishing

    def go(self, stand):
        """Along to another place at this water."""
        o = self.trip
        o.bring_in()                                                # (if it's out)
        if not o.go(stand):
            return
        self.stand = o.stand
        self.fade = 1.0
        self.settle()
        self.say(o.water.stands[self.stand]["name"], 2.5)
        procgen.play("footstep_grass", 0.4)

    def hands(self, f, dt):
        """What the player does, on whatever they're using."""
        o = self.trip
        dx, dy = self.ctl.look(self.look)
        k = 2.6 / max(300.0, min(f.width, f.height) * 1.4)
        side = ("right" in self.ctl.held or "d" in self.ctl.held) - ("left" in self.ctl.held or "a" in self.ctl.held)
        nod = ("up" in self.ctl.held) - ("down" in self.ctl.held)
        pads = self.ctl.pads
        if pads.active:
            sx, sy = pads.state.stick("l")[:2]
            side = sx if abs(sx) > 0.08 else side
            nod = (sy if abs(sy) > 0.15 else 0.0) or nod
        held = "space" in self.ctl.held or self.btn["cast"].held or (self.ctl.mouse and 1 in self.ctl.buttons)
        press = "space" in self.ctl.tapped or self.btn["cast"].pressed or (self.ctl.mouse and 1 in self.ctl.clicked)
        strike = "e" in self.ctl.tapped or self.btn["strike"].pressed or (self.ctl.mouse and 3 in self.ctl.clicked)
        self.reel = 0.0
        if o.state == "fight":                                      # the rod over to one side, and wind
            if dx:
                self.lean -= dx * k * 1.7
            elif not self.look.held:
                self.lean -= self.lean * min(1.0, dt * 1.4)
            self.lean += (-side - self.lean) * min(1.0, dt * 7.0) if side else 0.0
            self.lean = max(-1.0, min(1.0, self.lean))
            self.reel = 1.0 if held else 0.0
            to = math.atan2(o.on.x - o.at[0], o.on.z - o.at[2]) if o.line > 1.0 else self.yaw
            self.yaw += (max(-1.2, min(1.2, to)) - self.yaw) * min(1.0, dt * 2.0)
            self.pitch += ((-0.55 if o.icy else -0.16 - 0.5 / max(2.0, o.line)) - self.pitch) * min(1.0, dt * 2.0)
            return
        self.lean -= self.lean * min(1.0, dt * 4.0)
        self.yaw = max(-1.25, min(1.25, self.yaw - dx * k - side * dt * 0.9))
        self.pitch = max(-1.0, min(0.45, self.pitch - dy * k + nod * dt * 0.7))
        more = "w" in self.ctl.tapped or self.btn["more"].pressed
        less = "s" in self.ctl.tapped or self.btn["less"].pressed
        by = more - less - self.ctl.wheel
        if by and o.lure.kind == "bait":
            o.rig(depth=o.float_depth + (0.25 if o.float_depth + by * 0.1 < 4 else 1.0) * by)
            self.play_sound("bob", 0.3)
        if o.state == "ready":
            if self.charge is None:
                if press:
                    self.charge = 0.0
            else:
                self.charge += dt / 1.25
                if not held or o.icy:
                    p = self.charge % 2.0
                    o.cast(p if p < 1 else 2 - p, self.yaw)
                    self.charge, self.flick = None, 1.0
                    procgen.play("net_swish" if not o.icy else "bubble", 0.35)
            for n, key in enumerate(("1", "2", "3")):
                if key in self.ctl.tapped and n != self.stand:
                    self.go(n)
        elif o.state == "water":
            bite = o.on is not None and o.on.state == "bite"
            if strike or (press and bite):
                self.kick = 1.0
                o.strike()
            elif held and not (bite and press):
                self.reel = 1.0 if o.lure.kind != "bait" else 0.8
            if "r" in self.ctl.tapped:
                o.bring_in()
            if o.on is None and any(key in self.ctl.tapped for key in ("1", "2", "3")):
                self.go(next(n for n, key in enumerate(("1", "2", "3")) if key in self.ctl.tapped))
        if o.state in ("ready", "water"):
            by = ("period" in self.ctl.tapped or self.btn["move"].pressed) - ("comma" in self.ctl.tapped)
            if by:
                self.go((self.stand + by) % len(o.water.stands))
            if "q" in self.ctl.tapped or self.btn["tackle"].pressed:
                if o.state == "water":
                    o.bring_in()
                self.state = "tackle"

    def fish(self, f, dt):
        """A frame at the water."""
        o, c = self.trip, self.career
        self.hands(f, dt)
        if self.state != "play":
            return
        was = o.hour
        o.step(dt, self.reel, self.lean)
        if was < 5.0 <= o.hour:                                     # a new day, and its weather
            c.day += 1
            o.weather = self.weather()
        self.wind(dt)
        for e in o.pop_events():
            self.event(e)
        if self.match is not None:
            for name, species, weight in self.match.step(dt):
                self.news.append([f"{name}: {species}, {weigh(weight)}", 5.0])
            if self.match.over and o.state != "fight":
                self.match_over()

    def wind(self, dt):
        """The reel's clicks: as you wind, and faster as a fish takes line."""
        o = self.trip
        rate = 13.0 * self.reel if o.state in ("water", "fight") else 0.0
        run = o.state == "fight" and self.reel <= 0 and o.run > 0.5 and o.tension > 0.2
        if run:
            rate = 22.0
        self.clicks += rate * dt
        if self.clicks >= 1:
            self.clicks %= 1
            self.play_sound("whirr" if run else "click", 0.22 if run else 0.14)
        if o.state == "fight":
            buzz = max(0.0, o.tension - 0.45) * 1.2
            rumble.steady(min(1.0, buzz), min(1.0, 0.15 + buzz))

    def ring(self, x, z, size=1.0):
        self.rings.append([x, z, 0.0, size])

    def event(self, e):
        o, kind = self.trip, e[0]
        if kind == "splash":
            _, x, z, size = e
            self.ring(x, z, 0.6 + size)
            if size > 0.25:
                self.fx.spawn("splash", (x, 0.15 * size, z), 0.5 + 1.2 * size)
                procgen.play("splash", 0.15 + 0.3 * size)
            else:
                self.play_sound("plop", 0.4)
        elif kind == "dry":
            self.say("That's dry land.", 2.0)
        elif kind == "nibble":
            self.dip = 1.0
            self.ring(o.x, o.z, 0.5)
            self.play_sound("bob", 0.5)
            rumble.play("tick")
            self.talk("nibble")
        elif kind == "bite":
            self.under = 1.0
            self.ring(o.x, o.z, 1.0)
            procgen.play("splash" if o.lure.kind == "popper" else "bubble", 0.5)
            if o.lure.kind in ("popper", "fly"):
                self.fx.spawn("splash", (o.x, 0.2, o.z), 1.4)
            rumble.play("strike")
            self.say("Strike!", 1.2)
            self.talk("bite")
        elif kind == "hooked":
            self.lean, self.kick = 0.0, 1.0
            self.msg_t = 0.0
            procgen.play("splash", 0.5)
            self.fx.spawn("splash", (o.x, 0.2, o.z), 1.0 + e[1].length)
            if o.strength > 0.75:
                self.talk("big")
        elif kind in ("early", "late"):
            self.say("Too soon!" if kind == "early" else "Too late!", 2.0)
            self.talk(kind)
        elif kind == "stolen":
            self.say("It's had your bait.", 2.5)
            self.used()
        elif kind == "run":
            if e[1].stamina > 0.5 and o.strength > 0.6:
                self.talk("run")
        elif kind == "jump":
            self.fx.spawn("splash", (o.x, 0.4, o.z), 1.5 + 1.5 * e[1].length)
            procgen.play("splash", 0.6)
            self.ring(o.x, o.z, 2.0 + e[1].length)
            self.say("It's out of the water: ease off!", 1.5)
        elif kind == "weeds":
            self.say("It's in the weeds!", 1.5)
        elif kind == "beaten":
            self.say("It's tiring. Bring it in.", 2.0)
        elif kind in ("snap", "slip"):
            self.say("The line's gone!" if kind == "snap" else "It's slipped the hook!", 3.0)
            procgen.play("fail", 0.35)
            rumble.stop()
            rumble.play("jolt")
            self.kick = -1.0
            if kind == "snap":
                self.used()
            self.talk(kind)
        elif kind == "caught":
            self.caught(e[1])
        if kind == "in":
            self.dip = self.under = 0.0
            rumble.stop()
        self.happened(e)

    def used(self):
        """What was on the hook is gone."""
        c, o = self.career, self.trip
        c.used(c.lure)
        o.lure = F.LURES[c.lure]

    def caught(self, catch):
        c = self.career
        rumble.stop()
        rumble.play("success")
        procgen.play("splash", 0.5)
        self.flags, self.card, self.card_t = c.note(catch), catch, 0.0
        self.state = "card"
        if F.LURES[catch.lure].kind == "bait":
            self.used()
        event = next((x for x in ("legend", "new", "record") if x in self.flags), "caught")
        self.talk(event)
        if event != "caught":
            procgen.play("quest_complete" if event == "legend" else "discovery", 0.4)
        self.did("first")
        self.did("kinds", catch.species)
        night = catch.hour >= 21 or catch.hour < 5
        for name, got in (("stars", catch.stars == 3), ("sea", catch.species == "swordfish"),
                          ("top", catch.species == "bass" and catch.lure == "popper"),
                          ("night", catch.species == "catfish" and night)):
            if got:
                self.did(name)
        if catch.name:
            self.did("legends", catch.name)
        self.landed(catch)
        if self.match is not None:
            self.match.add(catch)
            c.release(catch)

    def put_by(self, keep):
        """The fish is dealt with: sold, given, or back in the water."""
        c, catch = self.career, self.card
        coins = None
        if self.match is not None:
            pass
        elif keep:
            coins, asked, done = c.keep(catch)
            if asked is None:
                self.say(f"Sold for {coins} coins", 2.5)
            elif done:
                self.say(f"{asked['who'][0].upper() + asked['who'][1:]} is delighted: {coins} coins", 3.5)
                self.did("asked")
            else:
                self.say(f"{asked['got']} of {asked['n']} for {asked['who']}", 3.0)
            if coins:
                procgen.play("coin", 0.4)
        else:
            self.say(f"Back it goes: {c.release(catch)} renown", 2.5)
            procgen.play("splash", 0.4)
            self.did("back")
            self.talk("back")
        self.trip.done()
        self.card, self.state = None, "play"
        self.look.take()
        self.kept(catch, coins)
        self.opened()
        self.save()

    def opened(self):
        """Any water a better name has opened."""
        new = self.career.let_in()
        if new:
            self.say("New water: " + ", ".join(F.WATERS[k]["title"] for k in new), 5.0)
            procgen.play("level_up", 0.5)
            self.talk("opened")
        if len(self.career.waters) == len(F.WATERS):
            self.did("waters")

    def start_match(self, match=None):
        """match: a fishing.Contest, or None for one of this water's own."""
        c = self.career
        self.match = match or F.Contest(self.kind, c.day * 10 + c.cups.get("entered", 0),
                                        skill=0.35 + 0.06 * len(c.cups))
        c.cups["entered"] = c.cups.get("entered", 0) + 1
        self.news = []
        self.state = "play"
        self.say(f"The match is on: your best {self.match.best} fish", 4.0)
        procgen.play("whistle", 0.5)

    def match_over(self):
        c = self.career
        place, (coins, renown) = self.match.place(), self.match.prize()
        c.coins, c.renown = c.coins + coins, c.renown + renown
        won = place == 1 and self.match.mine
        if won:
            c.cups[self.kind] = c.cups.get(self.kind, 0) + 1
            self.did("match")
        self.result = (place, coins, renown)
        self.talk("won" if won else "lost")
        procgen.play("crowd_cheer" if won else "whistle", 0.5)
        if self.trip.state == "water":
            self.trip.bring_in()
        self.state = "result"
        self.save()

    def rest(self, hour):
        """Time goes by."""
        o, c = self.trip, self.career
        if o.state == "water":
            o.bring_in()
        c.hour = o.hour
        if hour <= o.hour:
            c.day += 1
        c.hour = hour
        self.new_trip()
        self.arrive()
        self.save()

    # -- the camera and the rod

    def eye(self):
        o = self.trip
        x, y, z = o.at
        kind = o.water.stands[self.stand]["kind"]
        up = {"boat": 1.15, "hole": 1.15}.get(kind, 1.62)
        sway = 0.03 * math.sin(self.t * 0.9) if kind == "boat" else 0.0
        return np.array((x, y + up + sway, z), np.float64)

    def aim_camera(self, f):
        e = self.eye()
        cy, sy, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(self.pitch), math.sin(self.pitch)
        self.ahead = np.array((sy * cp, sp, cy * cp))
        self.right = np.array((-cy, 0.0, sy))
        self.cam.position, self.cam.target = e.astype(np.float32), (e + self.ahead * 10).astype(np.float32)
        self.cam.fov = 58 + (14 if f.height > f.width else 0) - (8 if self.state == "card" else 0)

    def rod(self, dt):
        """Where the rod is: its grip, its way, and the points of its tip as the pull bends it."""
        o = self.trip
        e, level = self.eye(), np.array((math.sin(self.yaw), 0.0, math.cos(self.yaw)))
        up, side = 0.62, 0.0
        if self.charge is not None:
            p = self.charge % 2.0
            up = 0.75 + 1.0 * (p if p < 1 else 2 - p)
        elif self.flick > 0:
            up = 0.15
        elif o.state == "water":
            up = 0.42 + 0.06 * (self.reel > 0) * math.sin(self.t * 9)
        elif o.state == "fight":
            up, side = 0.80 - 0.18 * min(1.2, o.tension), self.lean
        if o.icy:
            up = min(up, 0.35)
        up += 0.55 * self.kick
        self.rod_up += (up - self.rod_up) * min(1.0, dt * 11)
        self.rod_side += (side - self.rod_side) * min(1.0, dt * 8)
        a = self.yaw + 0.10 + self.rod_side * 0.75
        flat = np.array((math.sin(a), 0.0, math.cos(a)))
        way = unit(flat * math.cos(self.rod_up) + np.array((0.0, math.sin(self.rod_up), 0.0)))
        grip = e + level * 0.42 + self.right * 0.24 + np.array((0.0, -0.36, 0.0)) + way * 0.05
        return grip, way

    def rod_points(self, grip, way):
        """The tip bent over by the pull of the line: a list of points from the joint to the end."""
        o = self.trip
        load = 0.06
        if o.state == "fight":
            load = 0.12 + 0.85 * min(1.15, o.tension)
        elif o.state == "water":
            load = 0.10 + 0.12 * self.reel + 0.4 * self.under
        fly = o.rod.name == "brook"
        joint, tip = (0.27 + 1.35, 1.08) if fly else (0.27 + 1.2, 0.93)
        short = 0.55 if o.icy else 1.0
        at = grip + way * joint * short
        pts, n = [at], 9
        to = unit(self.lure_at() - at)
        for k in range(n):
            w = min(0.94, load * ((k + 1) / n) ** 0.9)
            at = at + unit(way * (1 - w) + to * w) * tip * short / n
            pts.append(at)
        return pts, joint, fly, short

    def lure_at(self):
        """Where the line goes: the lure, its float, or the fish."""
        o = self.trip
        if o.state in ("ready", "caught"):
            e = self.eye()
            return e + np.array((math.sin(self.yaw) * 1.9, -0.4, math.cos(self.yaw) * 1.9)) + self.right * 0.2
        if o.state == "cast":
            return np.array((o.x, o.y, o.z))
        if o.state == "fight" and o.leap > 0:
            return np.array((o.x, o.y + 0.1, o.z))
        if o.icy:
            hx, hz = o.water.stands[o.stand]["hole"]
            return np.array((hx, -0.05, hz))
        return np.array((o.x, 0.0, o.z))

    # -- drawing

    def flat(self, r, points, sizes, frame, colours):
        """Marks lying on the water."""
        p = np.asarray(points, np.float32).reshape(-1, 3)
        s = np.broadcast_to(np.asarray(sizes, np.float32).reshape(-1, 1), (len(p), 1))
        up, side = np.array([[0, 0, 1]], np.float32) * s, np.array([[-1, 0, 0]], np.float32) * s
        r.quads(self.sheet, np.stack([p - up - side, p - up + side, p + up + side, p + up - side], 1), frame, colours)

    def strip(self, r, pts, colour, wide=1.0):
        """The line: a ribbon that faces you, never thinner than you could see."""
        p = np.asarray(pts, np.float32)
        a, b = p[:-1], p[1:]
        e = self.cam.position
        side = np.cross(b - a, (a + b) / 2 - e)
        side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
        wa, wb = (0.0008 + 0.0011 * np.linalg.norm(q - e, axis=1, keepdims=True) for q in (a, b))
        r.quads(self.sheet, np.stack([a - side * wa * wide, a + side * wa * wide, b + side * wb * wide,
                                      b - side * wb * wide], 1), FULL, colour)

    def draw_fish(self, r, above):
        """The fish: dim shapes the deeper they are; above: only one that has leapt clear."""
        o, e = self.trip, self.cam.position
        deep, dark = self.world.look[4], self.world.look[5]
        for f in o.fish:
            if (f.y > 0.02) != above:
                continue
            d = math.dist((f.x, f.z), (e[0], e[2]))
            if d > 38 or -f.y > 5.0 or (o.icy and d > 4):
                continue
            rig = self.rig(f.kind.asset, f.kind.variant)
            lo, hi = rig.bounds
            size = f.length / float(hi[2] - lo[2])
            fast = 4 + 9 * min(2.0, f.speed)
            tail = 0.45 * math.sin(self.t * fast + f.x)
            m = scene.translate(f.x, f.y, f.z) @ scene.rotate_y(math.degrees(f.heading))
            if above:
                m = m @ scene.rotate_x(-45 + 90 * (1 - o.leap / 0.85)) @ scene.rotate_z(25)
            m = m @ scene.scale(size) @ scene.translate(0, -float(lo[1] + hi[1]) / 2, -float(lo[2] + hi[2]) / 2)
            k = 1.0 if above else 0.85 * math.exp(f.y * dark * 1.5)
            tint = (*(0.6 * q * (1 - k) + k for q in deep), 1.0)
            rig.draw(r, m, tint=tint, turn={"tail": tail})

    def draw_tackle(self, r, dt):
        """The rod, the line, and what's on the end of it."""
        o = self.trip
        grip, way = self.rod(dt)
        pts, joint, fly, short = self.rod_points(grip, way)
        spin = np.array((0.0, 1.0, 0.0))
        side = unit(np.cross(spin, way))
        m = np.eye(4, dtype=np.float32)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = side * 0.8, np.cross(way, side) * 0.8, way * short, grip
        colour = (0.16, 0.30, 0.20, 1) if not fly else (0.30, 0.18, 0.10, 1)
        self.rig("fishing/tackle", "fly_rod" if fly else "rod").draw(r, m, hide=("tip",))
        for k, (a, b) in enumerate(zip(pts, pts[1:])):
            way_k = b - a
            r.draw(self.stick, along(a, unit(way_k), float(np.linalg.norm(way_k)) * 1.04, 0.0058 - 0.00045 * k), None,
                   colour)
        end = pts[-1]
        to = self.lure_at()
        L, lure = o.lure, None
        if o.state in ("ready", "caught"):
            swing = 0.05 * math.sin(self.t * 2.1)
            to = end + np.array((swing, -0.55, swing * 0.5))
            lure = to
        elif o.state == "cast":
            lure = to
        elif o.state == "water" and L.kind in ("popper", "fly"):
            lure = np.array((o.x, 0.0, o.z))
        elif o.state == "water" and L.kind == "lure" and o.y > -1.5 and not o.icy:
            lure = np.array((o.x, o.y, o.z))
        way_out = float(np.linalg.norm(to - end))
        tight = {"fight": min(1.0, 0.4 + o.tension), "water": 0.35 + 0.6 * min(1.0, o.moved)}.get(o.state, 0.75)
        sag = (1 - tight) * way_out * 0.06
        if o.icy or o.state == "ready":
            sag = 0.0
        ks = np.linspace(0, 1, 15)[:, None]
        line = end + (to - end) * ks
        line[:, 1] -= (np.sin(np.pi * ks[:, 0]) * sag)
        line[:, 1] = np.maximum(line[:, 1], 0.004)
        L_light = float(np.mean(r.lights.ambient)) + 0.5 * float(np.mean(r.lights.sun))
        grey = min(1.0, 0.35 + 0.6 * L_light)
        hot = max(0.0, min(1.0, (o.tension - 0.75) * 4)) if o.state == "fight" else 0.0
        self.strip(r, line, (grey, grey * (1 - 0.6 * hot), grey * (1 - 0.7 * hot), 0.75))
        e = self.cam.position
        if L.kind == "bait" and o.state in ("ready", "cast", "water") and not o.icy:
            at = to if o.state != "water" else np.array((o.x, 0.0, o.z))
            size = 1.6 + max(0.0, float(np.linalg.norm(at - e)) - 3) * 0.42
            y = at[1] - (0.02 * size if o.state == "water" else 0.0)
            tip = 0.0
            if o.state == "water":
                y += 0.008 * size * math.sin(self.t * 2.3) - 0.05 * size * self.dip * abs(math.sin(self.dip * 9)) \
                    - 0.14 * size * self.under
                tip = 16 * self.dip * math.sin(self.t * 17) + 4 * math.sin(self.t * 1.7)
            self.rig("fishing/tackle", "float").draw(r, scene.translate(at[0], y, at[2]) @ scene.rotate_z(tip)
                                                     @ scene.scale(size))
        elif lure is not None and L.model:
            size = 1.0 + max(0.0, float(np.linalg.norm(lure - e)) - 3) * 0.16
            turn = math.degrees(math.atan2(end[0] - lure[0], end[2] - lure[2]))
            wob = 25 * math.sin(self.t * 22) * min(1.0, o.moved) if o.state == "water" else 0.0
            self.rig(*L.model).draw(r, scene.translate(*lure) @ scene.rotate_y(turn + wob * 0.4) @ scene.rotate_z(wob)
                                    @ scene.scale(size))
        elif lure is not None:                                      # a fly: a tuft
            far = float(np.linalg.norm(lure - e))
            r.sprites(self.sheet, [lure + np.array((0, 0.02, 0))], [0.02 + far * 0.006], SOFT, (0.95, 0.85, 0.6, 1.0))

    def draw_card_fish(self, r):
        """The catch, held up."""
        c = self.card
        kind = F.SPECIES[c.species]
        rig = self.rig(kind.asset, kind.variant)
        lo, hi = rig.bounds
        native = float(hi[2] - lo[2])
        shown = 0.55 + 0.35 * min(1.0, c.length / 1.6)
        size = shown / native
        e = self.eye()
        at = e + self.ahead * 1.5 + np.cross(self.right, self.ahead) * (0.13 + 0.02 * math.sin(self.t * 2))
        yaw = math.degrees(self.yaw) + 90 + 12 * math.sin(self.t * 1.3)
        m = scene.translate(*at) @ scene.rotate_y(yaw) @ scene.rotate_x(-6) @ scene.scale(size) \
            @ scene.translate(0, -float(lo[1] + hi[1]) / 2, -float(lo[2] + hi[2]) / 2)
        wriggle = 0.35 * math.sin(self.t * 11) * max(0.0, 1 - self.card_t / 2.5)
        rig.draw(r, m, turn={"tail": wriggle + 0.06 * math.sin(self.t * 2)}, tint=(1.15, 1.15, 1.15, 1))

    def draw_world(self, f, dt):
        o, r = self.trip, procgen.renderer()
        self.aim_camera(f)
        rain = 1.0 if o.weather == "rain" else 0.0
        self.rain += (rain - self.rain) * min(1.0, dt * 0.4)
        self.heavens.step(dt, sky_name(o.hour, o.weather))
        r.lights = L = self.heavens.lights()
        if sky_name(o.hour, "") == "night":                         # a moon to see by
            L.ambient = tuple(1.5 * v + 0.07 for v in L.ambient)
        low = {"dawn": 1.0, "dusk": 1.0}
        k = low.get(self.heavens.a, 0) * (1 - self.heavens.k) + low.get(self.heavens.b, 0) * self.heavens.k
        L.sun = tuple(v * (1 + 0.8 * k) for v in L.sun)             # low sun, but light enough to fish by
        L.ambient = tuple(v * (1 + 1.1 * k) + 0.05 * k for v in L.ambient)
        L.fog_near, L.fog_far = 60.0 - 25 * self.rain, 420.0 - 200 * self.rain
        if self.rain > 0.05:
            self.falling.step(dt, tuple(self.cam.position))
        scene.clear((*L.fog, 1.0))
        r.begin(self.cam, f, L)
        self.heavens.draw(r)
        self.world.draw(r, self.t)
        way = self.ahead
        for s in self.scenery:
            lo, hi = np.asarray(s.bounds[0]), np.asarray(s.bounds[1])
            if ((np.where(way > 0, hi, lo) - self.cam.position) * way).sum() > 0:
                s.draw(r)
        self.draw_fish(r, False)
        self.world.draw_water(r, self.t, self.heavens, self.rain)
        if o.icy:
            for s in o.water.stands:
                self.flat(r, [(s["hole"][0], -0.12, s["hole"][1])], 0.36, DISC, (*(0.8 * q for q in self.world.look[4]),
                                                                              1.0))
        self.draw_fish(r, True)
        if self.gulls is not None:
            for k in range(4):
                a = self.t * 0.16 + k * 1.7
                rad = 22 + 7 * k
                m = scene.translate(math.sin(a) * rad + 6, 9 + 2.5 * k + math.sin(self.t + k), 26 + math.cos(a) * rad) \
                    @ scene.rotate_y(math.degrees(a) + 90) @ scene.rotate_z(-14)
                flap = 0.35 * math.sin(self.t * 6 + k * 2) * (math.sin(self.t * 0.5 + k) > 0)
                self.gulls.draw(r, m, joints={"wing_l": flap, "wing_r": -flap})
        if self.rings:
            p = [(x, 0.012, z) for x, z, _, _ in self.rings]
            size = [0.15 + t * 0.9 * s for _, _, t, s in self.rings]
            self.flat(r, p, size, RING, [(0.95, 0.98, 1.0, 0.55 * max(0.0, 1 - t / 1.6)) for _, _, t, _ in self.rings])
        if self.charge is not None and not o.icy:                   # where it would come down
            p = self.charge % 2.0
            x, z = o.landing(p if p < 1 else 2 - p, self.yaw)
            wet = o.water.depth(x, z) > 0.08
            y = max(0.02, o.water.height(x, z) + 0.05)
            d = math.dist((x, z), o.at[::2])
            self.flat(r, [(x, y, z)], 0.4 + d * 0.035, RING, (1, 0.95, 0.6, 1.0) if wet else (1, 0.4, 0.3, 0.9))
        self.fx.draw(r)
        if self.state == "card":
            self.draw_card_fish(r)
        else:
            self.draw_tackle(r, dt)
        if self.rain > 0.05:
            self.falling.draw(r)
        r.end()

    # -- what's on the screen

    def hud(self, f):
        o, c, w, h = self.trip, self.career, f.width, f.height
        dl = imgui.get_foreground_draw_list()
        k = max(0.8, min(1.5, min(w, h) / 560))
        white, dim, dark = (244, 244, 236), (190, 202, 205), (10, 26, 30)
        self.tall = 72 + 18 * bool(self.goal)
        dl.add_rect_filled((8, 8), (8 + 196 * k, 8 + self.tall * k), hud.col(dark, 0.55), 8)
        if self.goal:
            tw = imgui.calc_text_size(self.goal)[0] / max(1.0, imgui.get_font_size())
            hud.text(dl, (18, 12 + 59 * k), white, self.goal, min(14 * k, 176 * k / max(1.0, tw)))
        hud.text(dl, (18, 12), white, o.water.title, 17 * k)
        hud.text(dl, (18, 12 + 21 * k), dim, f"{clock(o.hour)}, {WEATHER_NAMES[o.weather]}, day {c.day}", 14 * k)
        hud.text(dl, (18, 12 + 40 * k), (250, 214, 110), f"{c.coins} coins   {c.renown} renown", 14 * k)
        if self.match is not None:
            self.match_board(dl, k)
        if self.state == "play":
            (self.fight_bars if o.state == "fight" else self.tackle_line)(dl, w, h, k)
        stand = o.water.stands[self.stand]["kind"]
        if stand in ("hole", "boat") and o.state in ("water", "fight", "ready"):
            self.sounder(dl, w, h, k)
        if self.msg_t > 0:
            big = self.msg == "Strike!"
            hud.text(dl, (w / 2, h * 0.2), (255, 110, 80) if big else (255, 240, 170), self.msg,
                     (40 if big else 25) * k, centre=True, alpha=min(1.0, self.msg_t * 2))
        self.radio.draw(f, (w * 0.5, 40 * k if w > h else h * 0.27), min(w * 0.46, 420) if w > h else w * 0.9)
        if self.state == "play":
            self.buttons(dl, k)
            self.ctl.hint(f, "Click to fish  -  Esc frees the mouse")

    def tackle_line(self, dl, w, h, k):
        """What's on the hook, how deep it hangs, and what to press."""
        o, c = self.trip, self.career
        n = c.lures.get(c.lure, 0)
        text = F.LURE_NAMES[o.lure.name] + (f"  x{n}" if o.lure.kind == "bait" else "")
        x, y = w * 0.15, h * 0.915
        if not self.ctl.touch:
            x, y = 110 * k, h - 44 * k
        dl.add_rect_filled((x - 100 * k, y - 34 * k), (x + 100 * k, y - 8 * k), hud.col((10, 26, 30), 0.5), 6)
        hud.text(dl, (x, y - 21 * k), (244, 244, 236), text, 15 * k, centre=True)
        if o.lure.kind == "bait":
            under = o.water.depth(o.x, o.z) if o.state == "water" else 0.0
            deep = f"{o.float_depth:.1f} m deep" + (", on the bottom" if under and o.float_depth >= under - 0.1 else "")
            hud.text(dl, (x, y + 6 * k), (190, 202, 205), deep if len(deep) < 14 or not self.ctl.touch else
                     f"{o.float_depth:.1f} m", 14 * k, centre=True)
            if not self.ctl.touch:
                hud.text(dl, (x, y + 24 * k), (160, 172, 175), self.ctl.prompt("w", "W and S") + ": depth", 12 * k,
                         centre=True)
        if self.ctl.touch:
            return
        hold = self.ctl.prompt("space", "Hold the button")
        if o.state == "ready":
            tip = f"{hold}: {'drop the line' if o.icy else 'cast'}" if self.charge is None else "Let go to cast"
        elif o.state == "water":
            tip = f"{self.ctl.prompt('e', 'Right button')}: strike    {hold}: wind"
        else:
            tip = ""
        hud.text(dl, (w / 2, h - 26 * k), (225, 232, 228), tip, 15 * k, centre=True)
        hud.text(dl, (w - 120 * k, h - 26 * k), (160, 172, 175), self.ctl.prompt("q", "Q") + ": tackle   "
                 + self.ctl.prompt("Escape", "Esc") + ": bag", 13 * k, centre=True)

    def fight_bars(self, dl, w, h, k):
        """How hard the line is pulled, how far off the fish is, and which way to lean."""
        o = self.trip
        half, y = min(170 * k, w * 0.27), h * 0.80 if self.ctl.touch else h - 58 * k
        x = w * 0.42 if self.ctl.touch and w > h else w / 2
        dl.add_rect_filled((x - half - 10, y - 26 * k), (x + half + 10, y + 34 * k), hud.col((10, 26, 30), 0.6), 8)
        dl.add_rect_filled((x - half, y), (x + half, y + 14 * k), hud.col((60, 72, 74)), 4)
        at = lambda v: x - half + 2 * half * min(1.0, v / 1.2)  # noqa: E731
        dl.add_rect_filled((at(0.35), y), (at(0.8), y + 14 * k), hud.col((70, 120, 80)))
        dl.add_rect_filled((at(1.0), y), (at(1.2), y + 14 * k), hud.col((130, 45, 40)), 4)
        v = o.tension
        colour = (250, 90, 70) if v > 0.95 else (250, 200, 90) if v > 0.8 else (170, 230, 150)
        dl.add_rect_filled((x - half, y + 3 * k), (at(v), y + 11 * k), hud.col(colour), 3)
        word = "Give it line!" if v > 0.95 else "Slack: wind!" if v < 0.12 and o.fight_t > 1 else ""
        if not word and o.run > 0.5 and not o.icy:
            word = "Lean right" if o.side > 0 else "Lean left"
        hud.text(dl, (x, y - 14 * k), colour if word != "Slack: wind!" else (170, 210, 250), word or "Wind it in",
                 16 * k, centre=True)
        if o.run > 0.5 and not o.icy:                               # chevrons the way to lean
            s = 1 if o.side > 0 else -1                             # it goes left (+x): lean right
            for n in range(3):
                cx = x + s * (half * 0.55 + n * 13 * k)
                a = 0.35 + 0.65 * (int(self.t * 7) % 3 == n)
                dl.add_triangle_filled((cx, y - 20 * k), (cx + s * 9 * k, y - 14 * k), (cx, y - 8 * k),
                                       hud.col((255, 225, 120), a))
        hud.text(dl, (x - half, y + 17 * k), (220, 228, 224), f"{o.line:.0f} m of line", 13 * k)
        bar = 90 * k
        dl.add_rect_filled((x + half - bar, y + 21 * k), (x + half, y + 28 * k), hud.col((60, 72, 74)), 3)
        dl.add_rect_filled((x + half - bar, y + 21 * k), (x + half - bar + bar * o.on.stamina, y + 28 * k),
                           hud.col((120, 180, 230)), 3)

    def sounder(self, dl, w, h, k):
        """From a boat or a hole in the ice: what's under you, by depth."""
        o = self.trip
        hole = o.water.stands[self.stand].get("hole")
        x0, z0 = hole or ((o.x, o.z) if o.state != "ready" else (o.at[0], o.at[2]))
        deep = max(1.0, o.water.depth(x0, z0))
        x, wide = w - (150 if self.ctl.touch else 52) * k, 30 * k
        y0, y1 = h * 0.30, h * (0.60 if self.ctl.touch else 0.72)
        dl.add_rect_filled((x - wide - 6, y0 - 20 * k), (x + wide + 6, y1 + 20 * k), hud.col((8, 20, 24), 0.7), 8)
        at = lambda d: y0 + (y1 - y0) * min(1.0, max(0.0, d) / deep)  # noqa: E731
        dl.add_rect_filled((x - wide, y1), (x + wide, y1 + 5 * k), hud.col((190, 150, 90)), 2)
        dl.add_line((x - wide, y0), (x + wide, y0), hud.col((120, 200, 230), 0.8), 2)
        for f in o.fish:
            far = math.dist((f.x, f.z), (x0, z0))
            if far < 5.5 and f.state != "hooked":
                s = min(wide * 0.8, (5 + 16 * f.length) * k)
                y = at(-f.y)
                dx = (far / 5.5) * wide * (1 if f.x > x0 else -1) * -0.6
                dl.add_rect_filled((x + dx - s / 2, y - 2.5 * k), (x + dx + s / 2, y + 2.5 * k),
                                   hud.col((120, 230, 140), 1 - 0.6 * far / 5.5), 3)
        if o.state != "ready":
            y = at(-o.y)
            dl.add_line((x, y0), (x, y), hud.col((255, 255, 255), 0.35), 1)
            dl.add_circle_filled((x, y), 4 * k, hud.col((255, 120, 80)))
        hud.text(dl, (x, y0 - 11 * k), (190, 220, 225), "sounder", 11 * k, centre=True)
        hud.text(dl, (x, y1 + 12 * k), (220, 200, 160), f"{deep:.0f} m", 12 * k, centre=True)

    def match_board(self, dl, k):
        m = self.match
        x, y = 8, 8 + (self.tall + 8) * k
        rows = m.board()
        dl.add_rect_filled((x, y), (x + 196 * k, y + (26 + 17 * len(rows)) * k), hud.col((10, 26, 30), 0.55), 8)
        left = int(m.left)
        hud.text(dl, (x + 10, y + 4), (255, 240, 170), f"Match  {left // 60}:{left % 60:02d}", 15 * k)
        for n, (name, weight, count) in enumerate(rows):
            col = (255, 255, 255) if name == "You" else (185, 198, 200)
            hud.text(dl, (x + 10, y + (23 + 17 * n) * k), col, f"{n + 1}  {name}", 13 * k)
            hud.text(dl, (x + 128 * k, y + (23 + 17 * n) * k), col, weigh(weight) if count else "-", 13 * k)
        for n, (text, t) in enumerate(self.news[-3:]):
            hud.text(dl, (x + 10, y + (34 + 17 * (len(rows) + n)) * k), (200, 220, 215), text, 12 * k,
                     alpha=min(1.0, t))

    def buttons(self, dl, k):
        if not self.ctl.touch:
            return
        o = self.trip
        shown = [(self.btn["cast"], {"ready": "DROP" if o.icy else "CAST"}.get(o.state, "WIND"), (30, 100, 110), True),
                 (self.btn["strike"], "STRIKE", (130, 60, 40), o.state == "water"),
                 (self.btn["less"], "-", (16, 36, 42), o.lure.kind == "bait" and o.state != "fight"),
                 (self.btn["more"], "+", (16, 36, 42), o.lure.kind == "bait" and o.state != "fight"),
                 (self.btn["tackle"], "TACKLE", (16, 36, 42), o.state != "fight"),
                 (self.btn["move"], "MOVE", (16, 36, 42), o.state != "fight"),
                 (self.btn["bag"], "BAG", (16, 36, 42), True)]
        for btn, label, col, on in shown:
            if on:
                x0, y0, x1, y1 = btn.rect()
                c = (x0 + x1) / 2, (y0 + y1) / 2
                r = min(x1 - x0, y1 - y0) * (0.36 if btn is self.btn["cast"] else 0.42)
                hot = btn is self.btn["strike"] and o.on is not None and o.on.state == "bite"
                dl.add_circle_filled(c, r, hud.col((230, 80, 50) if hot else col, 0.85 if btn.held or hot else 0.55))
                hud.text(dl, c, (244, 244, 236), label, min(15 * k, r * 0.52), centre=True)

    # -- the menus

    def window(self, f, title, width=460, where=0.5):
        imgui.set_next_window_pos((f.width / 2, f.height * where), imgui.Cond_.always, (0.5, where))
        imgui.set_next_window_size((min(width, f.width - 16), 0))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 12))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def tackle(self, f):
        """The tackle box: what's on the hook, and which rod."""
        o, c = self.trip, self.career
        self.window(f, "Tackle box", 520)
        for name in c.lures:
            L = F.LURES[name]
            n = f"  x{c.lures[name]}" if L.kind == "bait" else ""
            if imgui.radio_button(f"{F.LURE_NAMES[name]}{n}##{name}", c.lure == name):
                c.lure = name
                procgen.play("ui_click", 0.3)
            if c.lure == name:
                imgui.set_item_default_focus()
                imgui.text_disabled("    " + L.note)
        if len(c.rods) > 1:
            imgui.separator_text("Rod")
            for name in c.rods:
                R = F.RODS[name]
                if imgui.radio_button(f"{R.title}: casts {R.reach:.0f} m, holds {R.line:.0f} kg##{name}",
                                      c.rod == name):
                    c.rod = name
        o.rig(c.rod, c.lure)
        if imgui.button("Fish", (-1, 44)) or "q" in self.ctl.tapped or "escape" in self.ctl.tapped:
            self.state = "play"
            self.look.take()
        imgui.end()

    def card_window(self, f):
        c, catch = self.career, self.card
        kind = F.SPECIES[catch.species]
        self.window(f, catch.name or catch.species.capitalize(), 440, 0.97)
        imgui.text(f"{weigh(catch.weight)}, {catch.length * 100:.0f} cm   " + "*" * catch.stars)
        for flag, words in (("legend", "The great fish of this water!"), ("new", "A new page in the journal."),
                            ("record", "Your biggest yet.")):
            if flag in self.flags:
                imgui.text_colored((1, 0.85, 0.4, 1), words)
        imgui.text_wrapped(kind.note)
        if self.match is not None:
            if imgui.button("On the scales", (-1, 44)) or self.card_t > 6:
                self.put_by(True)
            imgui.set_item_default_focus()
        else:
            a = c.wanted(catch)
            if a:
                label = f"For {a['who']}, for {a['why']}" + (f" ({a['pay']} coins)" if a["got"] + 1 >= a["n"] else "")
            else:
                label = f"Keep it: {catch.value} coins"
            keep = imgui.button(label, (-1, 44))
            imgui.set_item_default_focus()
            back = imgui.button(f"Put it back: {catch.renown} renown", (-1, 40))
            if self.card_t > 0.5 and (keep or back):
                self.put_by(keep)
        imgui.end()

    def options(self):
        """The boxes to tick, for a title or the options page."""
        _, self.speak = imgui.checkbox("People talk aloud", self.speak)
        controls.option(self.ctl)

    def page_options(self, f):
        self.options()
        self.leaving()

    def bag(self, f):
        """The bag: where to go, what to buy, who wants what, and the journal."""
        c = self.career
        self.window(f, f"Day {c.day}, {clock(self.trip.hour)}:  {c.coins} coins, {c.renown} renown", 580)
        go = imgui.button("Back to the water", (-1, 42))
        imgui.set_item_default_focus()
        if go or "escape" in self.ctl.tapped:
            self.state = "play"
            self.look.take()
        if imgui.begin_tab_bar("bag"):
            pages = [("Waters", self.page_waters), ("Shop", self.page_shop), ("Wanted", self.page_wanted),
                     ("Journal", self.page_journal), ("Options", self.page_options)]
            for name, page in pages if self.shop else pages[:1] + pages[2:]:
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    imgui.begin_child("page", (0, max(120, min(340, f.height - 190))))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    def page_waters(self, f):
        c, busy = self.career, self.match is not None or self.trip.state == "fight"
        if busy:
            imgui.text_disabled("There's a match on." if self.match is not None else "There's a fish on.")
        for k, W in F.WATERS.items() if len(c.waters) > 1 or c.stock is None else ():
            if k not in c.waters:
                imgui.text_disabled(f"{W['title']}: opens at {W['price']} renown")
            elif k == self.kind:
                imgui.text(f"{W['title']}: you're here")
            elif imgui.button(f"{W['title']}##{k}", (-1, 34)) and not busy:
                self.visit(k)
        if busy:
            return
        imgui.separator_text("Here")
        for n, s in enumerate(self.trip.water.stands):
            if imgui.radio_button(s["name"], n == self.stand) and n != self.stand:
                self.state = "play"
                self.go(n)
        if self.matches and imgui.button("Enter a match: 4 minutes, best three fish", (-1, 38)):
            self.start_match()
        if not self.resting:
            return
        imgui.separator_text("Rest until")
        for n, (name, hour) in enumerate(PARTS):
            if n:
                imgui.same_line()
            if imgui.button(name, (104, 34)):
                self.rest(hour)

    def page_shop(self, f):
        c = self.career
        for what, name, price in c.shop():
            it = F.RODS[name] if what == "rod" else F.LURES[name]
            title = it.title if what == "rod" else F.LURE_NAMES[name] + (f", {it.pack}" if it.pack > 1 else "")
            dear = price > c.coins
            imgui.begin_disabled(dear)
            if imgui.button(f"{price} coins##{name}", (104, 34)) and c.buy(what, name):
                procgen.play("coin", 0.5)
                if self.trip.state == "water":
                    self.trip.bring_in()
                self.trip.rig(c.rod, c.lure)
                self.save()
            imgui.end_disabled()
            imgui.same_line()
            more = f" (casts {it.reach:.0f} m, holds {it.line:.0f} kg)" if what == "rod" else ""
            have = f" [{c.lures[name]} in the box]" if what == "lure" and name in c.lures else ""
            imgui.text_wrapped(f"{title}{more}{have}. {it.note}")

    def page_wanted(self, f):
        for a in self.career.asked:
            n = f"{a['n']} {a['species']}" if a["n"] > 1 else f"a {a['species']}"
            least = f" of {a['least']:.1f} kg or more" if a["least"] else ""
            who = a["who"][0].upper() + a["who"][1:]
            imgui.text_wrapped(f"{who} wants {n}{least}, for {a['why']}.")
            got = f", {a['got']} so far" if a["got"] else ""
            imgui.text_disabled(f"    {a['pay']} coins and {a['renown']} renown{got}")

    def page_journal(self, f):
        c = self.career
        here, title = self.kinds(self.trip.water), self.trip.water.title
        every = F.SPECIES if c.stock is None else {k: s for k, s in F.SPECIES.items() if k in here or k in c.records}
        imgui.text(f"{len(c.records)} of {len(every)} kinds, {sum(r['count'] for r in c.records.values())} fish")
        for name, kind in every.items():
            r = c.records.get(name)
            where = title if c.stock is not None else ", ".join(
                w["title"] for k, w in F.WATERS.items() if name in w["stock"] and k in c.waters)
            if r is None:
                if where:
                    imgui.text_disabled(f"An empty page: something in {where}")
                continue
            imgui.separator_text(name.capitalize())
            x, y = imgui.get_cursor_screen_pos()
            sheet = self.pictures[kind.asset].get(kind.asset, kind.variant, rows=["idle"])
            imgui.dummy((130, 56))
            if sheet is not None:
                cw, ch = sheet.info["cell"]
                s = min(126 / cw, 54 / ch)
                row = next(iter(sheet.info["animations"]))
                uv0, uv1 = sheet.uv(row)
                imgui.get_window_draw_list().add_image(sheet.texture.id, (x, y), (x + cw * s, y + ch * s), uv0, uv1)
            imgui.same_line()
            best = max(kind.hours)
            when = " and ".join(t for t, v in zip(("dawn", "day", "dusk", "night"), kind.hours) if v >= best - 0.05)
            likes = sorted(kind.likes, key=kind.likes.get)[-2:][::-1]
            imgui.text_wrapped(f"{r['count']} caught, the best {weigh(r['weight'])}, {r['length'] * 100:.0f} cm. "
                               f"{kind.note} "
                               f"Feeds best: {when}. Likes: {' and '.join(F.LURE_NAMES[k].lower() for k in likes)}.")
        if c.legends:
            imgui.separator_text("Great fish")
            imgui.text_wrapped(", ".join(c.legends))

    def result_window(self, f):
        place, coins, renown = self.result
        self.window(f, "The match is over")
        for n, (name, weight, count) in enumerate(self.match.board()):
            text = f"{n + 1}.  {name}   {weigh(weight) if count else 'nothing'}"
            if name == "You":
                imgui.text_colored((1, 0.85, 0.4, 1), text)
            else:
                imgui.text(text)
        if coins:
            imgui.text(f"{('First', 'Second', 'Third')[place - 1]}: {coins} coins and {renown} renown")
        on = imgui.button("Fish on", (-1, 44))
        imgui.set_item_default_focus()
        if on:
            self.match, self.state = None, "play"
            self.opened()
            self.look.take()
        imgui.end()

    # -- each frame

    def play(self, f, dt):
        """A frame's fishing, in state "play": opens the bag, or does what the player says."""
        if "p" in self.ctl.tapped or self.btn["bag"].pressed:
            self.open()
        else:
            self.fish(f, dt)

    def open(self, tab=None):
        self.state, self.charge, self.tab = "bag", None, tab
        rumble.stop()

    def tick(self, dt):
        """What goes on whether anybody's fishing or not: the words, the rings on the water, the music."""
        self.t += dt
        if self.state == "card":
            self.card_t += dt
        self.radio.update(dt)
        self.msg_t -= dt
        self.flick = max(0.0, self.flick - dt * 2.2)
        self.kick -= self.kick * min(1.0, dt * 4)
        self.dip = max(0.0, self.dip - dt * 1.6)
        o = self.trip
        biting = o is not None and o.on is not None and o.on.state == "bite"
        self.under += ((1.0 if biting else 0.0) - self.under) * min(1.0, dt * 14)
        self.fade = max(0.0, self.fade - dt * 1.6)
        for q in self.rings:
            q[2] += dt
        self.rings = [q for q in self.rings if q[2] < 1.6]
        for q in self.news:
            q[1] -= dt
        self.news = [q for q in self.news if q[1] > 0]
        if self.tune is not None:
            self.tune.update()

    def curtain(self, f):
        """The dark of getting from one place to another, over the picture."""
        if self.fade > 0:
            imgui.get_background_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             hud.col((4, 12, 16), self.fade))

    def windows(self, f):
        """Whatever window the state has open."""
        {"bag": self.bag, "tackle": self.tackle, "card": self.card_window,
         "result": self.result_window}.get(self.state, lambda f: None)(f)
