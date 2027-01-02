"""A titan's fight (titan.Battle) seen and heard: its ground, the titan and its foes, shots, missiles and falls, the
chase and cockpit views, the radar. Titan Command's pilot (titan_play.Pilot) and the maker's titan games
(titan_war.TitanWar) both show theirs with it.

    field = titan_view.Field(battle, sky="day")
    loader = procgen.Loader(field.build(), "Raising the hills")
    each frame: battle.step(dt, ...); field.step(dt); field.draw(f, dt), and field.radar(f) in the ImGui frame

step() takes the battle's events, shows them, and returns them for the game to answer in words.
"""

import math
import random

import numpy as np

from andopy_gui import clouds, imgui, procgen, rumble, scene
from andopy_gui.maker import titan

VIEWS = ("chase", "bridge")
SOUNDS = ("stomp", "cannon", "explosion", "missile_launch", "small_explosion", "alarm", "amb_wind", "ui_confirm")
PLACES = {"fort": ("military/patch", "base"), "works": ("industrial/patch", "works"),
          "power": ("industrial/patch", "power"), "depot": ("industrial/patch", "depot")}
PLACE_SIZE = 2.6                                   # a place is drawn this much bigger, as the foes are
SKY = {"mountains": "dawn", "dunes": "day", "canyon": "dusk", "tundra": "overcast"}     # for "auto"


class Field:
    """A battle's picture and sounds (see the module doc)."""

    def __init__(self, battle, sky="auto", weather="none", seed=0):
        self.b, self.seed = battle, int(seed)
        self.sky_name, self.weather_name = sky, weather
        self.view_k = 0
        self.cam = scene.Camera(fov=60, near=3.0, far=12000)
        self.eye, self.glance, self.shake = None, 0.0, 0.0
        self.clip, self.clip_t, self.step_t = "idle", 0.0, 0.0
        self.ready = False

    # ------------------------------------------------------------------ making it
    def build(self):
        """A generator for procgen.Loader; returns this Field."""
        b, seed = self.b, self.seed
        yield 0.05, "Painting the titan"
        procgen.texture("hangar")
        procgen.texture("wilds")
        yield 0.15, "Raising the hills"
        from procibattle import landscape
        self.terrain = procgen.Terrain(b.land)
        far = procgen.landscape("plains", seed + 1, size=32, cell=600.0,      # out to the horizon, under the hills
                                palette=landscape.STYLES[b.spec["land"]]["palette"])
        self.backdrop = procgen.Static(far.model(4, water=False))
        yield 0.4, "Waking the titan"
        self.model = model = procgen.build("titan/colossus", b.kind, seed)
        self.rig = procgen.Rig(model)
        yield 0.5, "Flexing its joints"
        self.rig.clips
        yield 0.6, "Fitting the bridge"
        self.height = b.height = float(model.meta.get("height", b.height))
        # the bridge's view: from the hull's face in front of the bridge (the model's front at its height)
        s = self.rig.sockets().get("bridge")
        s = np.array([0.0, self.height * 0.75, 0.0]) if s is None else np.asarray(s, dtype=float)
        pts = np.array([p for t in model.world_mesh().tris for p in t[:3]], dtype=float)
        w = self.height * 0.1        # clear of the head, the chest and the shoulders round it
        near = pts[(np.abs(pts[:, 0] - s[0]) < w) & (np.abs(pts[:, 1] - s[1]) < w)]
        front = float(near[:, 2].max()) if len(near) else float(s[2])
        self.bridge_eye = np.array([s[0], s[1], front + self.height * 0.03])
        self.cab = procgen.Cockpit(model)
        self.rigs = {}
        kinds = self._kinds()
        for k, kind in enumerate(kinds):
            yield 0.7 + 0.18 * k / max(1, len(kinds)), f"Sending for the {titan.FOE_NAMES[kind].lower()}"
            self.foe_rig(kind)
        yield 0.88, "Marking the ground"
        self.place = self.gate = None
        if b.base is not None:
            asset, variant = PLACES[b.spec["place"]]
            self.place = procgen.Static(procgen.build(asset, variant, seed))
        if b.goal == "reach":
            self.gate = procgen.Static(procgen.build("aircraft/airfield", "ring", 0, size=80.0))
        yield 0.93, "Lighting the sky"
        wx = self.weather_name
        self.weather = procgen.Weather(wx, seed, box=(150.0, 70.0, 150.0), limit=700) if wx != "none" else None
        look = self.sky_name
        if look == "auto":
            look = (self.weather.preset["sky"] if self.weather is not None else None) or \
                SKY.get(b.spec["land"], "day")
        self.sky = procgen.Sky(look, seed)
        # (round the chest of the tallest of them, and well over the others' heads)
        low = b.ground(b.x, b.z)
        self.clouds = clouds.Layer(low + 178.0, low + 226.0, 0.7 * clouds.cover(look), seed, size=2600.0)
        for name in SOUNDS:
            procgen.sound(name)
        self.fx = procgen.Effects()
        self.ready = True
        yield 1.0, "Ready"
        return self

    def _kinds(self):
        b = self.b
        if b.waves is None:
            return [k for k in titan.COMERS if k != "rival"]      # (a rival is made when one first comes)
        out = {e.kind for e in b.foes}
        for w in b.waves:
            out |= set(w)
        return sorted(out)

    def foe_rig(self, kind):
        if kind not in self.rigs:
            asset, variant = titan.FOES[kind]["model"]
            self.rigs[kind] = rig = procgen.Rig(procgen.build(asset, variant, self.seed), team="red")
            rig.clips                                              # made now, not mid-fight
        return self.rigs[kind]

    # ------------------------------------------------------------------ what happens
    @staticmethod
    def sound(name, volume=0.8, pitch=1.0):
        try:
            procgen.play(name, volume, pitch)
        except Exception:  # noqa: BLE001  no sound here
            pass

    def where(self, e):
        """The middle of a foe."""
        return np.array([e.x, self.b.ground(e.x, e.z) + e.y + 4.0 * e.size, e.z])

    def matrix(self):
        b = self.b
        return procgen.yaw_matrix(b.x, b.ground(b.x, b.z), b.z, b.heading)

    def muzzles(self):
        out = [p for n, p in self.rig.sockets(self.matrix()).items() if n.startswith("muzzle")]
        b = self.b
        return out or [np.array([b.x, b.ground(b.x, b.z) + self.height * 0.6, b.z])]

    def step(self, dt):
        """Shows what has happened; the battle's events, now taken."""
        b = self.b
        events, b.events = b.events, []
        for what, d in events:
            fn = getattr(self, "_on_" + what, None)
            if fn is not None:
                fn(d)
        self.shake = max(0.0, self.shake - dt * 1.6)
        for m in b.missiles:                            # each a spark on its arc, with smoke behind it
            if m["t"] > 0:
                p = self._missile(m)
                self.fx.spawn("tracer", p, size=self.height * 0.045, speed=2.0)
                if random.random() < dt * 18.0:
                    self.fx.spawn("smoke", p, size=self.height * 0.05, rise=1.0, speed=1.6, color=(1, 1, 1, 0.7))
        self._animate(dt)
        self.fx.step(dt)
        if self.weather is not None:
            self.weather.step(dt, np.asarray(self.cam.position, dtype=np.float32))
        return events

    def _missile(self, m):
        b, k = self.b, m["t"] / m["time"]
        side = (m["from"] % 2 - 0.5) * 2.0
        f = b.forward()
        a = np.array([b.x, b.ground(b.x, b.z) + self.height * 0.8, b.z]) + \
            np.array([f[1], 0.0, -f[0]]) * side * self.height * 0.18
        c = self.where(m["foe"])
        up = self.height * (0.5 + 0.15 * m["from"])
        return a + (c - a) * k + np.array([0.0, up * 4.0 * k * (1.0 - k), 0.0])

    def _animate(self, dt):
        b, rig = self.b, self.rig
        if b.down_t > 0:
            if self.clip != "die":
                self.clip, self.clip_t = "die", 0.0
            self.clip_t += dt
            return
        if self.clip == "die":
            self.clip, self.clip_t = "idle", 0.0
        firing = self.clip == "fire" and self.clip_t <= rig.clip_length("fire")
        if abs(b.ahead) > 0.15 and not firing:
            if self.clip != "walk":
                self.clip, self.clip_t = "walk", 0.0
            self.clip_t += dt * titan.PACE * (1.0 if b.ahead > 0 else -0.5)
            self.step_t += dt * titan.PACE
            if self.step_t > rig.clip_length("walk") / 2:
                self.step_t = 0.0
                self.sound("stomp", 0.7, 0.6)
                rumble.play("jolt", 0.7)
        else:
            self.clip_t += dt
            if self.clip == "walk" or self.clip == "fire" and not firing:
                self.clip, self.clip_t = "idle", 0.0

    def _on_shot(self, d):
        self.clip, self.clip_t = "fire", 0.0
        self.sound("cannon", 0.9)
        rumble.play("heavy")
        aim, H = np.array(d["aim"], dtype=float), self.height
        for m in self.muzzles()[:2]:
            self.fx.spawn("muzzle_flash", m, size=H * 0.08)
            for k in range(1, 9):                       # the shot's trail
                self.fx.spawn("tracer", m + (aim - m) * (k / 9.0), size=H * 0.03, speed=1.5)
        self.fx.spawn("explosion", aim, size=40.0 if d["foe"] is not None else 25.0)
        self.fx.spawn("dust", aim, size=35.0, rise=2.0)

    def _on_salvo(self, d):
        self.sound("missile_launch", 0.8)
        rumble.play("shot")

    def _on_overheat(self, d):
        self.sound("alarm", 0.4, 1.4)

    def _on_stomp(self, d):
        b, H = self.b, self.height
        self.sound("stomp", 1.0, 0.45)
        rumble.play("explosion")
        self.shake = 1.0
        y = b.ground(b.x, b.z)
        for k in range(10):
            a = math.tau * k / 10
            self.fx.spawn("dust", (b.x + math.sin(a) * H * 0.45, y + 6.0, b.z + math.cos(a) * H * 0.45), size=H * 0.4,
                          rise=3.0)

    def _on_hit(self, d):
        if d["by"] == "missiles":
            self.fx.spawn("explosion", self.where(d["foe"]), size=28.0)
            self.sound("small_explosion", 0.4)

    def _on_kill(self, d):
        e = d["foe"]
        at = self.where(e)
        big = 1.0 + 1.5 * (e.kind in ("rival", "bunker"))
        self.fx.spawn("explosion", at, size=30.0 * big)
        self.fx.spawn("fire", at - (0, 6.0, 0), size=14.0 * big, hold=6.0)
        self.sound("explosion", 0.8)
        rumble.play("explosion", 0.5)

    def _on_hurt(self, d):
        b, e = self.b, d["foe"]
        way = np.array([0.0, 0.0, 1.0])
        if e is not None:
            way = np.array([e.x - b.x, 0.0, e.z - b.z])
            way /= max(1e-3, float(np.linalg.norm(way)))
        at = np.array([b.x, b.ground(b.x, b.z) + self.height * random.uniform(0.3, 0.8), b.z])
        self.fx.spawn("impact", at + way * self.height * 0.15, size=10.0)
        self.sound("small_explosion", 0.35)
        rumble.play("hurt", 0.8)
        self.shake = max(self.shake, 0.25)

    def _on_down(self, d):
        rumble.play("crash")
        self.sound("explosion", 0.9, 0.7)

    def _on_base_hit(self, d):
        x, z = self.b.base
        at = (x + random.uniform(-60, 60), self.b.ground(x, z) + 12.0, z + random.uniform(-60, 60))
        self.fx.spawn("explosion", at, size=24.0)
        if d["left"] < 0.5:
            self.fx.spawn("smoke", at, size=30.0, hold=10.0, rise=4.0)
        self.sound("small_explosion", 0.3)

    def _on_wave(self, d):
        self.sound("alarm", 0.5)

    def _on_mark(self, d):
        self.sound("ui_confirm", 0.8)

    # ------------------------------------------------------------------ the picture
    @property
    def inside(self):
        return VIEWS[self.view_k] == "bridge"

    def next_view(self):
        self.view_k = (self.view_k + 1) % len(VIEWS)
        self.eye = None

    def camera(self, dt, glance=0.0):
        b, H = self.b, self.height
        if self.inside:
            sway = 0.0
            if self.clip == "walk":                     # the head rolls with the stride
                sway = 0.02 * math.sin(self.clip_t / max(0.1, self.rig.clip_length("walk")) * math.tau)
            self.glance += (glance * 1.1 - self.glance) * min(1.0, dt * 6.0)
            lean = sway + 0.05 * self.shake * math.sin(b.time * 40.0)
            self.cab.seat(self.cam, self.matrix() @ scene.rotate_z(math.degrees(lean)), at=self.bridge_eye, nod=-0.06,
                          turn=self.glance)
            self.eye = None
            return
        self.cab.leave(self.cam)
        fx, fz = b.forward()
        p, f = np.array([b.x, b.ground(b.x, b.z), b.z], dtype=float), np.array([fx, 0.0, fz])
        want = p - f * H * 1.5 + np.array([0.0, H * 1.1, 0.0])
        if self.eye is None:
            self.eye = want
        self.eye = self.eye + (want - self.eye) * min(1.0, dt * 3.0)
        self.eye[1] = max(self.eye[1], b.ground(self.eye[0], self.eye[2]) + 5.0)
        jolt = self.shake * H * 0.02 * math.sin(b.time * 45.0)
        self.cam.position = self.eye + (0.0, jolt, 0.0)
        self.cam.target = p + f * H * 0.8 + np.array([0.0, H * 0.45, 0.0])

    def draw(self, f, dt, glance=0.0):
        b, r = self.b, procgen.renderer()
        self.camera(dt, glance)
        self.sky.apply(r.lights)
        L = r.lights
        if self.weather is not None:                    # a walker's fog would hide a titan's own feet
            self.weather.apply(L)
            L.fog_near, L.fog_far = max(L.fog_near * 14.0, 250.0), max(L.fog_far * 14.0, 1700.0)
        else:
            L.fog_near, L.fog_far = max(L.fog_near, 2500.0), max(L.fog_far, 9000.0)
        self.clouds.step(dt)
        self.clouds.apply(L, self.cam.position)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.backdrop.draw(r, scene.translate(0.0, -6.0, 0.0))
        self.terrain.draw(r, b.time)
        if self.place is not None:
            x, z = b.base
            left = b.base_health / b.max_base
            shade = 0.45 + 0.55 * left
            self.place.draw(r, procgen.yaw_matrix(x, b.ground(x, z) + 0.5, z, 0.0, PLACE_SIZE),
                            tint=(shade, shade, shade, 1))
        if self.gate is not None:
            self._gates(r)
        if not self.inside:
            self.rig.draw(r, self.matrix(), clip=self.clip, time=self.clip_t)
        for e in b.foes:
            self._foe(r, e)
        self.clouds.draw(r)
        self.fx.draw(r)
        if self.weather is not None:
            self.weather.draw(r)
        if self.inside:
            hull, target = b.hull / b.max_hull, b.target()
            self.cab.draw(r, speed=abs(b.ahead) * b.walk_speed, walk=b.ahead, strafe=b.turning, roll_stick=b.turning,
                          pitch_stick=-b.ahead, hull=hull, power=min(1.0, b.fire_t / b.reload), heat=b.heat / 100.0,
                          ammo=min(1.0, b.salvo_t / titan.SALVO_WAIT), heading=-math.radians(b.heading),
                          warn=hull < 0.35 or b.down_t > 0 or b.hot, lock=target is not None)
        r.end()

    def _foe(self, r, e):
        rig, b = self.foe_rig(e.kind), self.b
        y = b.ground(e.x, e.z) + e.y
        m = procgen.yaw_matrix(e.x, y, e.z, e.yaw, e.size)
        if e.alive:
            clip = "walk" if e.walking and "walk" in rig.clips else "idle"
            joints = {p: e.t * 25.0 for p in rig.model.parts if p.startswith("prop")} if e.y else None
            rig.draw(r, m, clip=clip, time=e.t * (titan.PACE if e.kind == "rival" else 1.0), turn=joints)
        elif "die" in rig.clips:
            rig.draw(r, m, clip="die", time=e.dead_t, tint=(0.4, 0.4, 0.4, 1))
        else:                                           # no fall of its own: it drops, or lies there burnt out
            drop = min(e.y, 60.0 * e.dead_t * e.dead_t)
            rig.draw(r, scene.translate(0.0, -drop, 0.0) @ m @ scene.rotate_z(min(20.0, 60.0 * e.dead_t)),
                     tint=(0.3, 0.3, 0.3, 1))

    def _gates(self, r):
        """A ring stands on each mark still to walk to, high enough to walk through."""
        b = self.b
        size = max(1.0, self.height * 1.5 / 80.0)
        px, pz = b.x, b.z                              # each faces the way it's come at
        for k, (x, z) in enumerate(b.marks):
            if k >= b.mark:
                yaw = math.degrees(math.atan2(x - px, z - pz))
                bright = 1.0 if k == b.mark else 0.55
                self.gate.draw(r, procgen.yaw_matrix(x, b.ground(x, z) + 36.0 * size, z, yaw, size),
                               tint=(bright, bright, bright, 1))
                px, pz = x, z

    # ------------------------------------------------------------------ over the picture
    def panel(self):
        """Lines and bars for the window in the corner: the hull, the guns, the missiles and the wave."""
        b, wide = self.b, (220, 0)
        imgui.progress_bar(b.hull / b.max_hull, wide, f"Hull {int(b.hull / b.max_hull * 100)}")
        ready = min(1.0, b.fire_t / b.reload)
        imgui.progress_bar(b.heat / 100.0 if b.hot else ready, wide,
                           "Guns too hot" if b.hot else "Guns ready" if ready >= 1.0 else "Reloading")
        salvo = min(1.0, b.salvo_t / titan.SALVO_WAIT)
        imgui.progress_bar(salvo, wide, "Missiles ready" if salvo >= 1.0 else "Loading missiles")
        if b.base is not None:
            imgui.progress_bar(b.base_health / b.max_base, wide, f"The place {int(b.base_health)}")

    def radar(self, f):
        """What's round the titan, its nose up, and the sight. The foe the guns are on is bracketed."""
        b, (w, h) = self.b, (f.width, f.height)
        dl = imgui.get_foreground_draw_list()
        size = min(w, h) * 0.26
        ox, oy = w - size - 14, 14
        cx, cy = ox + size / 2, oy + size / 2
        dl.add_circle_filled((cx, cy), size / 2, imgui.color_u32(0.05, 0.12, 0.08, 0.6))
        dl.add_circle((cx, cy), size / 2, imgui.color_u32(0.3, 1.0, 0.5, 0.6), 0, 2)
        k = size / 2 / titan.GUN_RANGE
        hd = math.radians(b.heading)

        def spot(x, z, edge=False):
            dx, dz = x - b.x, z - b.z
            rx = (dz * math.sin(hd) - dx * math.cos(hd)) * k   # to the right of the heading: (-cos, sin)
            rz = (dx * math.sin(hd) + dz * math.cos(hd)) * k
            d = math.hypot(rx, rz)
            if d > size / 2 - 4:
                if not edge:
                    return None
                rx, rz = rx / d * (size / 2 - 4), rz / d * (size / 2 - 4)
            return cx + rx, cy - rz
        if b.base is not None:
            x, y = spot(*b.base, edge=True)
            dl.add_rect_filled((x - 5, y - 5), (x + 5, y + 5), imgui.color_u32(0.4, 0.75, 1.0, 1))
        if b.goal == "reach" and b.mark < len(b.marks):
            dl.add_circle(spot(*b.marks[b.mark], edge=True), 6, imgui.color_u32(1.0, 0.85, 0.3, 1), 0, 3)
        for e in b.foes:
            at = spot(e.x, e.z, edge=e.kind == "bunker") if e.alive else None
            if at is not None:
                dl.add_circle_filled(at, 6 if e.kind in ("rival", "bunker") else 4, imgui.color_u32(1.0, 0.35, 0.3, 1)
                                     if not e.y else imgui.color_u32(1.0, 0.7, 0.2, 1))
        dl.add_triangle_filled((cx, cy - 8), (cx - 6, cy + 6), (cx + 6, cy + 6), imgui.color_u32(0.4, 0.9, 1, 1))
        # the sight, and what it's on
        sx, sy = (w / 2, h * 0.45) if scene.through is None else scene.middle(w, h)
        col = imgui.color_u32(1, 0.85, 0.3, 0.8)
        dl.add_circle((sx, sy), 18, col, 0, 2)
        dl.add_line((sx - 30, sy), (sx - 22, sy), col, 2)
        dl.add_line((sx + 22, sy), (sx + 30, sy), col, 2)
        e = b.target()
        at = procgen.project(self.cam, f, self.where(e)) if e is not None else None
        if at is not None:
            x, y = at[0], at[1]
            red, d, n = imgui.color_u32(1, 0.35, 0.25, 0.95), 20, 8
            for i in (-1, 1):
                for j in (-1, 1):
                    dl.add_line((x + i * d, y + j * d), (x + i * (d - n), y + j * d), red, 2)
                    dl.add_line((x + i * d, y + j * d), (x + i * d, y + j * (d - n)), red, 2)
