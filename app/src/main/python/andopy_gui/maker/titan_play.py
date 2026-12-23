"""Aboard a titan, and at its controls: walk its decks (procibattle walkable/titan), ride the turbolift
between them, take the command chair on the bridge to pilot it, and get up again to walk the decks.

    from andopy_gui.maker import titan_play
    cmd = titan_play.Command(view, ui, titan="warden", seed=3)
    gl.run(view, cmd.frame)

Aboard, the decks are a maker project (aboard_project): one third-person level per deck, each with a start
in its lift lobby, the lift's controls in the car (a "lift" entity: USE picks the deck) and crew at their
posts; the bridge starts by the command chair, a "seat" entity. Taking the seat (F, or USE) hands over to the
pilot's view (Pilot): the titan on open ground, seen from behind (chase) or the pilot's own seat (V). W/S walk,
A/D turn, Space (or FIRE) fires at the walkers coming over the hills, F (or STAND) gets up: back on the
bridge, standing by the chair. Esc on the decks opens a pause menu.
"""

import math
import random

import numpy as np

from andopy_gui import awards, imgui, procgen, rumble, scene, touch
from andopy_gui.maker import project as proj
from andopy_gui.maker import runtime

TITANS = ["bastion", "paladin", "warden", "seraph", "ark", "drake"]
FOES = ["striker", "assault", "raptor", "spider", "crab"]
VIEWS = ["chase", "bridge"]
PACE = 2.5     # the walk clip played this much faster (and the titan as much faster): its feet stay planted
CREW = {   # deck: [(name, model variant, lines)]
    "bridge": [("Helm officer Ressa", "soldier", ["Helm answers to the chair, commander. She's yours when you "
                                                  "sit down.", "Every step she takes shakes the coffee off the "
                                                  "consoles."]),
               ("Sensors chief Damo", "office", ["Walkers on the long scan. They come in over the hills.",
                                                 "The window's real glass, a hand thick. Don't lean on it."])],
    "war_room": [("Strategist Ilvane", "office", ["The plot shows every walker in range. They never come "
                                                  "alone.", "Keep moving, commander. A titan standing still "
                                                  "is a target."])],
    "weapons_control": [("Gunnery chief Oskar", "soldier", ["Give the word from the chair and we fire.",
                                                            "The guns reload slower than you'd like. Pick "
                                                            "your shots."])],
    "mess_hall": [("Cook Benna", "worker", ["Stew again. Walking a titan makes the crew hungry.",
                                            "Sit anywhere. Mind the trays when she takes a step."])],
    "quarters": [("Off-watch tech Pell", "worker", ["Trying to sleep. Every footstep's a small earthquake."])],
    "medbay": [("Doctor Amsel", "medic", ["Sprains, mostly. People forget to hold on when she turns.",
                                          "Come back if you hurt yourself on the lift."])],
    "head": [("Rating Juno", "worker", ["Occupied! Try the next one."])],
    "engineering": [("Chief engineer Varra", "worker", ["The reactor's steady. Push her as hard as you like.",
                                                        "Each leg has its own pumps. Hear them hiss on every "
                                                        "step?"]),
                    ("Engine tech Lom", "worker", ["Don't touch anything yellow."])],
}


def _decks():
    from procibattle.kits import titandecks
    return titandecks.DECKS, titandecks.NAMES


# --------------------------------------------------------------------------- aboard

def aboard_project(titan="warden", seed=0, crew=True):
    """A maker project of the titan's decks: one third-person level per deck (walkable/titan, the titan's
    style), each with a start in its lift lobby, the lift (its stops: every deck), and crew at their posts.
    The bridge starts by the command chair, where a seat entity is."""
    decks, names = _decks()
    d = proj.default_data("third_person", f"Aboard the {titan.capitalize()}")
    d["about"] = "Walk the decks, ride the lift, and take the chair on the bridge to pilot the titan."
    d["player"]["model"] = {"asset": "characters/modern", "variant": "soldier", "seed": 4}
    d["player"]["attack"] = {"kind": "melee", "damage": 5, "rate": 0.6, "range": 1.5}
    d["loot"]["on"] = False
    labels = {names[k]: names[k] for k in decks}
    levels = []
    for k, deck in enumerate(decks):
        lv = proj.new_level(names[deck], "walkable/titan", deck, int(seed), params={"titan": titan})
        lv["encounters"]["on"] = False
        lv["goal"] = "none"
        lv["environment"].update(sky="auto", weather="none", temp=20, hazards="off", music="none",
                                 ambient="amb_wind")
        ents = lv["entities"]
        start = proj.new_entity("start", (0.0, 0.0, 0.0), "Start")
        start["anchor"] = "spot:stand" if deck == "bridge" else "spot:lift"
        ents.append(start)
        lift = proj.new_entity("lift", (0.0, 0.0, 0.0), "Turbolift", model=None,
                               stops=[names[x] for x in decks], labels=labels)
        lift["anchor"] = "spot:car"
        ents.append(lift)
        if deck == "bridge":
            seat = proj.new_entity("seat", (0.0, 0.0, 0.0), "The command chair", model=None, to="")
            seat["anchor"] = "spot:chair"
            ents.append(seat)
        if crew:
            for j, (name, look, lines) in enumerate(CREW.get(deck, [])):
                who = proj.new_entity("npc", (0.0, 0.0, 0.0), name,
                                      model={"asset": "characters/modern", "variant": look, "seed": k * 7 + j},
                                      role="crew", lines=list(lines), generated=False)
                who["anchor"] = f"spot:crew:{j}"
                ents.append(who)
        levels.append(lv)
    d["levels"] = levels
    return proj.Project(d)


# --------------------------------------------------------------------------- at the controls

class Foe:
    """A walker coming for the titan: it walks in, stops at its range and fires."""

    def __init__(self, rig, x, z, size):
        self.rig, self.x, self.z, self.size = rig, x, z, size
        self.yaw, self.health, self.alive = 0.0, 3, True
        self.t, self.dead_t, self.reload = random.random() * 4.0, 0.0, random.uniform(2.0, 5.0)
        self.speed = 6.0 + random.random() * 4.0


PAD = {"rt": ("@fire", "Fire"), "a": ("@fire", ""), "y": ("@view", "View"), "b": ("@stand", "Stand up"),
       "start": ("@stand", "")}       # a gamepad's buttons at the controls (andopy_gui.gamepad)


class Pilot:
    """The titan on open ground, its pilot in the chair: walk it, turn it, fire, get up (see the module doc).
    Made a step at a time (build(), for procgen.Loader); frame(f) returns "stand" when the pilot gets up."""

    def __init__(self, cmd):
        self.cmd = cmd
        self.view_k = 0
        self.cam = scene.Camera(fov=60, near=1.0, far=12000)
        self.pad = touch.layer(cmd.view)
        self.owners = []
        self.msg, self.msg_t = "", 0.0

    def build(self):
        titan, seed = self.cmd.titan, self.cmd.seed
        yield 0.05, "Painting the titan"
        procgen.texture("hangar")
        procgen.texture("wilds")
        yield 0.15, "Raising the hills"
        self.land = procgen.landscape("hills", seed, size=96, cell=50.0)
        self.terrain = procgen.Terrain(self.land)
        far = procgen.landscape("plains", seed + 1, size=32, cell=600.0)   # out to the horizon, under the hills
        self.backdrop = procgen.Static(far.model(4, water=False))
        yield 0.45, "Waking the titan"
        model = procgen.build("titan/colossus", titan, seed)
        self.rig = procgen.Rig(model)
        clips = self.rig.clips
        self.height = float(model.meta.get("height", 100.0))
        self.walk_speed = float(clips["walk"].get("speed") or self.height * 0.04) * PACE
        # the bridge's view: from the hull's face in front of the bridge (the model's front at its height)
        s = self.rig.sockets().get("bridge")
        s = np.array([0.0, self.height * 0.75, 0.0]) if s is None else np.asarray(s, dtype=float)
        pts = np.array([p for t in model.world_mesh().tris for p in t[:3]], dtype=float)
        w = self.height * 0.1        # clear of the head, the chest and the shoulders round it
        near = pts[(np.abs(pts[:, 0] - s[0]) < w) & (np.abs(pts[:, 1] - s[1]) < w)]
        front = float(near[:, 2].max()) if len(near) else float(s[2])
        self.bridge_eye = np.array([s[0], s[1], front + self.height * 0.03])
        self.cab = procgen.Cockpit(model)
        self.stride = (0.0, 0.0)               # the walk and turn sticks, for the cockpit
        yield 0.7, "Sending the walkers"
        self.foe_rigs = [procgen.Rig(procgen.build("mech/walker", v, seed + k), team="red")
                         for k, v in enumerate(FOES)]
        for r in self.foe_rigs:
            r.clips   # made now, not mid-fight
        yield 0.9, "Lighting the sky"
        self.sky = procgen.Sky("day", seed)
        for name in ("stomp", "cannon", "explosion", "missile_launch", "small_explosion", "alarm", "amb_wind"):
            procgen.sound(name)
        self.x = self.z = 0.0
        self.heading = 0.0
        self.clip, self.clip_t = "idle", 0.0
        self.fire_t = 0.0            # time since the last shot
        self.reload = 2.2
        self.hull = self.max_hull = 100.0
        self.down_t = 0.0            # how long the titan has been down
        self.kills, self.wave = 0, 0
        self.unhurt = True                     # this wave
        self.foes = []
        self.fx = procgen.Effects()
        self.eye = None
        self.step_t = 0.0
        yield 1.0, "Ready"
        return self

    # -- the controls
    def enter(self):
        pad = self.pad
        for o in self.owners:
            pad.remove(o)
        self.stick = pad.stick((0, 0.3, 0.45, 1), radius=70)
        self.fire_btn = pad.button((0.8, 0.62, 1, 1), name="fire")
        self.stand_btn = pad.button((0.8, 0.38, 1, 0.6), name="stand")
        self.view_btn = pad.button((0.62, 0.78, 0.8, 1), name="view")
        self.owners = [self.stick, self.fire_btn, self.stand_btn, self.view_btn]
        self.say("You have the titan. F to stand up.")
        if not self.foes:
            self.next_wave()

    def leave(self):
        for o in self.owners:
            self.pad.remove(o)
        self.owners = []

    def say(self, text, t=4.0):
        self.msg, self.msg_t = text, t

    # -- the world
    def ground(self, x, z):
        half = self.land.extent * 0.5 - self.land.cell
        x, z = max(-half, min(half, x)), max(-half, min(half, z))
        return float(self.land.height_at(x, z))

    def next_wave(self):
        self.wave += 1
        self.cmd.cups.best("wave", self.wave)
        self.cmd.cups.best("waves", self.wave)
        n = 2 + self.wave
        half = self.land.extent * 0.5 - 200.0
        for k in range(n):
            a = math.radians(self.heading + random.uniform(-70, 70)) + (math.pi if k % 3 == 2 else 0.0)
            r = random.uniform(700.0, 1000.0)
            x = max(-half, min(half, self.x + math.sin(a) * r))
            z = max(-half, min(half, self.z + math.cos(a) * r))
            self.foes.append(Foe(self.foe_rigs[k % len(self.foe_rigs)], x, z, 3.0))
        self.say(f"Wave {self.wave}: {n} walkers inbound.")
        procgen.play("alarm", 0.5)

    def matrix(self):
        return procgen.yaw_matrix(self.x, self.ground(self.x, self.z), self.z, self.heading)

    def forward(self):
        h = math.radians(self.heading)
        return np.array([math.sin(h), 0.0, math.cos(h)], dtype=np.float32)

    def _ahead(self, foe):
        """Is a walker in front of the titan?"""
        d, f = np.array([foe.x - self.x, foe.z - self.z]), self.forward()
        return d[0] * f[0] + d[1] * f[2] > 0.97 * math.hypot(*d)

    def fire(self):
        if self.fire_t < self.reload or self.down_t > 0:
            return
        self.fire_t = 0.0
        self.clip, self.clip_t = "fire", 0.0
        mat = self.matrix()
        sockets = self.rig.sockets(mat)
        muzzles = [p for n, p in sockets.items() if n.startswith("muzzle")] or \
            [np.array([self.x, self.ground(self.x, self.z) + self.height * 0.6, self.z])]
        procgen.play("cannon", 0.9)
        rumble.play("heavy")
        f = self.forward()
        best, bd = None, None
        for e in self.foes:
            if not e.alive:
                continue
            d = np.array([e.x - self.x, 0.0, e.z - self.z])
            dist = float(np.linalg.norm(d))
            if dist < 1e-3 or dist > 1400.0:
                continue
            if float(np.dot(d / dist, f)) < math.cos(math.radians(35)):
                continue
            if bd is None or dist < bd:
                best, bd = e, dist
        aim = np.array([best.x, self.ground(best.x, best.z) + 6.0, best.z]) if best is not None else \
            muzzles[0] + f * 900.0 + np.array([0.0, -self.height * 0.3, 0.0])
        for m in muzzles[:2]:
            self.fx.spawn("muzzle_flash", m, size=self.height * 0.08)
            for k in range(1, 9):     # the shot's trail
                self.fx.spawn("tracer", m + (aim - m) * (k / 9.0), size=self.height * 0.03, speed=1.5)
        self.fx.spawn("explosion", aim, size=40.0 if best is not None else 25.0)
        self.fx.spawn("dust", aim, size=35.0, rise=2.0)
        if best is not None:
            best.health -= 2
            if best.health <= 0 and best.alive:
                best.alive, best.dead_t = False, 0.0
                self.kills += 1
                self.cmd.cups.unlock("kill")
                self.cmd.cups.add("kills")
                self.fx.spawn("fire", aim, size=14.0, hold=6.0)
                procgen.play("explosion", 0.8)
                rumble.play("explosion", 0.5)

    def step(self, dt):
        keys = self.cmd.keys
        self.fire_t += dt
        self.msg_t = max(0.0, self.msg_t - dt)
        if self.down_t > 0:                    # knocked down: the crew get it up again
            self.down_t += dt
            self.clip, self.clip_t = "die", self.clip_t + dt
            if self.down_t > 8.0:
                self.down_t, self.hull = 0.0, self.max_hull
                self.clip, self.clip_t = "idle", 0.0
                self.say("Back on its feet. Hull mended.")
                self.cmd.cups.unlock("rise")
        else:
            sx, sy = self.stick.value
            ahead = keys.axis(("s", "down"), ("w", "up")) - sy
            turn = keys.axis(("a", "left"), ("d", "right")) + sx
            ahead, turn = max(-1.0, min(1.0, ahead)), max(-1.0, min(1.0, turn))
            self.stride = (ahead, turn)
            self.heading = (self.heading - turn * 14.0 * dt) % 360.0   # right is +turn: yaw falls, as elsewhere
            if abs(ahead) > 0.15:
                speed = self.walk_speed * (ahead if ahead > 0 else ahead * 0.5)
                f = self.forward()
                half = self.land.extent * 0.5 - 150.0
                self.x = max(-half, min(half, self.x + f[0] * speed * dt))
                self.z = max(-half, min(half, self.z + f[2] * speed * dt))
                if self.clip != "fire" or self.clip_t > self.rig.clip_length("fire"):
                    if self.clip != "walk":
                        self.clip, self.clip_t = "walk", 0.0
                    self.clip_t += dt * PACE * (1.0 if ahead > 0 else -0.5)
                    self.step_t += dt * PACE
                    if self.step_t > self.rig.clip_length("walk") / 2:
                        self.step_t = 0.0
                        procgen.play("stomp", 0.7, pitch=0.6)
                        rumble.play("jolt", 0.7)
                else:
                    self.clip_t += dt
            else:
                self.clip_t += dt
                if self.clip == "walk" or (self.clip == "fire" and self.clip_t > self.rig.clip_length("fire")):
                    self.clip, self.clip_t = "idle", 0.0
            if keys.down("space", 1) or self.fire_btn.held:
                self.fire()
        # the walkers
        live = 0
        for e in self.foes:
            e.t += dt
            if not e.alive:
                e.dead_t += dt
                continue
            live += 1
            dx, dz = self.x - e.x, self.z - e.z
            dist = math.hypot(dx, dz)
            e.yaw = math.degrees(math.atan2(dx, dz))
            if dist > 260.0:
                e.x += dx / dist * e.speed * dt
                e.z += dz / dist * e.speed * dt
            e.reload -= dt
            if e.reload <= 0 and dist < 700.0:
                e.reload = random.uniform(3.0, 6.0)
                hit = np.array([self.x, self.ground(self.x, self.z) + self.height * random.uniform(0.3, 0.8),
                                self.z]) - np.array([dx, 0.0, dz]) / dist * self.height * 0.15
                self.fx.spawn("impact", hit, size=10.0)
                procgen.play("small_explosion", 0.35)
                if self.down_t <= 0:
                    self.hull -= 4.0
                    self.unhurt = False
                    rumble.play("hurt", 0.8)
                    if self.hull <= 0:
                        self.hull, self.down_t = 0.0, 0.01
                        rumble.play("crash")
                        self.clip, self.clip_t = "die", 0.0
                        self.say("The titan is down! The crew are getting it up.")
        self.foes = [e for e in self.foes if e.alive or e.dead_t < 6.0]
        if live == 0 and self.down_t <= 0:
            if self.wave and self.unhurt:
                self.cmd.cups.unlock("clean")
            self.unhurt = True
            self.next_wave()
        self.fx.step(dt)

    # -- drawing
    def camera(self, dt):
        p = np.array([self.x, self.ground(self.x, self.z), self.z], dtype=np.float32)
        f = self.forward()
        H = self.height
        if VIEWS[self.view_k] == "bridge":
            sway = 0.0
            if self.clip == "walk":            # the head rolls with the stride
                sway = 0.02 * math.sin(self.clip_t / max(0.1, self.rig.clip_length("walk")) * math.tau)
            self.cab.seat(self.cam, self.matrix() @ scene.rotate_z(math.degrees(sway)), at=self.bridge_eye, nod=-0.06)
            self.eye = None
            return
        self.cab.leave(self.cam)
        want = p - f * H * 1.5 + np.array([0.0, H * 1.1, 0.0])
        if self.eye is None:
            self.eye = want
        self.eye = self.eye + (want - self.eye) * min(1.0, dt * 3.0)
        self.eye[1] = max(self.eye[1], self.ground(self.eye[0], self.eye[2]) + 5.0)
        self.cam.position = self.eye
        self.cam.target = p + f * H * 0.8 + np.array([0.0, H * 0.45, 0.0])

    def draw(self, f, dt):
        r = procgen.renderer()
        self.camera(dt)
        self.sky.apply(r.lights)
        L = r.lights
        L.fog_near, L.fog_far = max(L.fog_near, 2500.0), max(L.fog_far, 9000.0)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.backdrop.draw(r, scene.translate(0.0, -6.0, 0.0))
        self.terrain.draw(r)
        inside = VIEWS[self.view_k] == "bridge"
        if not inside:
            self.rig.draw(r, self.matrix(), clip=self.clip, time=self.clip_t)
        for e in self.foes:
            m = procgen.yaw_matrix(e.x, self.ground(e.x, e.z), e.z, e.yaw, e.size)
            if e.alive:
                e.rig.draw(r, m, clip="walk" if math.hypot(self.x - e.x, self.z - e.z) > 260.0 else "idle", time=e.t)
            else:
                e.rig.draw(r, m, clip="die", time=e.dead_t, tint=(0.4, 0.4, 0.4, 1))
        self.fx.draw(r)
        if inside:
            ahead, turn = self.stride
            hull = self.hull / self.max_hull
            self.cab.draw(r, speed=abs(ahead) * self.walk_speed, walk=ahead, strafe=turn, roll_stick=turn,
                          pitch_stick=-ahead, hull=hull, power=min(1.0, self.fire_t / self.reload),
                          heat=max(0.1, 0.9 - self.fire_t * 0.2), warn=hull < 0.35 or self.down_t > 0,
                          lock=any(e.alive and self._ahead(e) for e in self.foes))
        r.end()

    def hud(self, f):
        keys = self.cmd.keys
        w, h = f.width, f.height
        dl = imgui.get_foreground_draw_list()
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("titan", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        imgui.text(f"The {self.cmd.titan.capitalize()}   {VIEWS[self.view_k]} view")
        imgui.progress_bar(self.hull / self.max_hull, (220, 0), f"Hull {int(self.hull)}")
        ready = min(1.0, self.fire_t / self.reload)
        imgui.progress_bar(ready, (220, 0), "Guns ready" if ready >= 1.0 else "Reloading")
        imgui.text(f"Wave {self.wave}   walkers down: {self.kills}")
        if not keys.touch:
            imgui.text("   ".join(f"{b}: {what.lower()}" for b, what in keys.pads.help()) if keys.pads.active
                       else "W/S walk  A/D turn  Space fire  V view  F stand up")
        if self.msg_t > 0:
            imgui.text_wrapped(self.msg)
        imgui.end()
        # the radar: walkers round the titan, the nose up
        size = min(w, h) * 0.26
        ox, oy = w - size - 14, 14
        cx, cy = ox + size / 2, oy + size / 2
        dl.add_circle_filled((cx, cy), size / 2, imgui.color_u32(0.05, 0.12, 0.08, 0.6))
        dl.add_circle((cx, cy), size / 2, imgui.color_u32(0.3, 1.0, 0.5, 0.6), 0, 2)
        k = size / 2 / 1400.0
        hd = math.radians(self.heading)
        for e in self.foes:
            if not e.alive:
                continue
            dx, dz = e.x - self.x, e.z - self.z
            rx = dz * math.sin(hd) - dx * math.cos(hd)     # to the right of the heading: (-cos, sin)
            rz = dx * math.sin(hd) + dz * math.cos(hd)
            d = math.hypot(rx, rz) * k
            if d < size / 2:
                dl.add_circle_filled((cx + rx * k, cy - rz * k), 4, imgui.color_u32(1.0, 0.35, 0.3, 1))
        dl.add_triangle_filled((cx, cy - 8), (cx - 6, cy + 6), (cx + 6, cy + 6), imgui.color_u32(0.4, 0.9, 1, 1))
        # the sight
        sx, sy = w / 2, h * 0.45
        col = imgui.color_u32(1, 0.85, 0.3, 0.8)
        dl.add_circle((sx, sy), 18, col, 0, 2)
        dl.add_line((sx - 30, sy), (sx - 22, sy), col, 2)
        dl.add_line((sx + 22, sy), (sx + 30, sy), col, 2)
        if not keys.touch:
            return
        for btn, label in ((self.fire_btn, "FIRE"), (self.stand_btn, "STAND"), (self.view_btn, "VIEW")):
            x0, y0, x1, y1 = btn.rect()
            c = ((x0 + x1) / 2, (y0 + y1) / 2)
            dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.4,
                                 imgui.color_u32(0.8, 0.8, 0.8, 0.45 if btn.held else 0.2))
            dl.add_text((c[0] - len(label) * 3.5, c[1] - 7), imgui.color_u32(1, 1, 1, 0.95), label)
        x0, y0, x1, y1 = self.stick.rect()
        cx, cy = self.stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)
        vx, vy = self.stick.value
        dl.add_circle((cx, cy), self.stick.radius_px, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
        dl.add_circle_filled((cx + vx * self.stick.radius_px, cy + vy * self.stick.radius_px),
                             self.stick.radius_px * 0.35, imgui.color_u32(1, 1, 1, 0.3))

    def frame(self, f):
        """A frame at the controls: "stand" once the pilot gets up, else None."""
        keys = self.cmd.keys
        keys.pads.bind(PAD)
        keys.update(playing=False)             # (the mouse stays free)
        keys.pads.playing = True
        dt = min(f.dt, 0.05)
        self.step(dt)
        self.draw(f, dt)
        self.cmd.ui.new_frame(f)
        self.hud(f)
        self.cmd.ui.render()
        up = keys.tap("f", "e", "escape") or self.stand_btn.pressed
        if keys.tap("v") or self.view_btn.pressed:
            self.view_k = (self.view_k + 1) % len(VIEWS)
        keys.end_frame()
        return "stand" if up else None


# --------------------------------------------------------------------------- the two together

def _awards(titan, keep):
    """The titan game's achievements."""
    A = awards.Award
    return awards.Awards("titan_command", [
        A("chair", "Hands on the Levers", "Take the pilot's chair", icon="up"),
        A("kill", "First Shot of the Day", "Bring down a walker", icon="attack"),
        A("kills", "Scrap Field", "Bring down 100 walkers", icon="bomb", goal=100),
        A("wave", "Nobody Sleeps", "Reach wave 5", icon="danger", goal=5),
        A("waves", "Watch Without End", "Reach wave 12", icon="shield", goal=12),
        A("clean", "Not a Scratch", "Clear a wave with the hull untouched", icon="armour"),
        A("rise", "Back on Its Feet", "Go down, and have the crew get you up again", icon="health"),
        A("decks", "The Grand Tour", "Set foot on every deck", icon="map", goal=len(titan))], keep=keep)


class Command:
    """Walking aboard a titan and piloting it, in one view (see the module doc). titan: a titan/colossus
    variant; start: "aboard" (on the bridge by the chair) or "pilot" (in the chair); keep: whether its
    achievements (cups) are kept."""

    def __init__(self, view, ui, titan="warden", seed=0, start="aboard", keep=True):
        if titan not in TITANS:
            raise ValueError(f"titan must be one of {TITANS}, not {titan!r}")
        self.view, self.ui, self.titan, self.seed = view, ui, titan, int(seed)
        self.keys = runtime.keys_for(view)
        self.project = aboard_project(titan, seed)
        self.decks = [lv["name"] for lv in self.project.levels]
        self.bridge = 0
        self.cups = _awards(self.decks, keep)
        self.prepared = {}
        self.game = None
        self.pilot = Pilot(self)
        self.loader = None
        self.state = None
        self.deck = self.bridge
        if start == "pilot":
            self.take_controls()
        else:
            self.board(self.bridge)

    def board(self, index):
        """Aboard at a deck (the bridge: standing by the chair)."""
        if self.state == "pilot":
            self.pilot.leave()
        self.game = runtime.Game(self.project, self.view, self.ui, level=index, editor=True,
                                 prepared=self.prepared)
        self.prepared = self.game.prepared
        self.game.on_seat = lambda seat: self.take_controls()
        self.state = "aboard"

    def take_controls(self, seat=None):
        if self.game is not None:
            self.deck = self.game.index
            self.game.finish()
            self.game = None
        if getattr(self.pilot, "land", None) is None:
            self.loader = procgen.Loader(self.pilot.build(), "Taking the controls")
            self.state = "loading"
        else:
            self.state = "pilot"
            self.pilot.enter()
        self.cups.unlock("chair")

    def frame(self, f):
        if self.state == "aboard":
            g = self.game
            if g.state == "play":
                self.cups.collect("decks", self.decks[g.index])
            keep = g.frame(f)
            if not keep:                     # Esc on the decks: the pause menu
                self.deck = g.index
                g.finish()
                self.game = None
                self.state = "paused"
            return True
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, self.ui, (0.04, 0.05, 0.06, 1), f"The {self.titan.capitalize()}")
                return True
            self.state = "pilot"
            self.pilot.enter()
            return True
        if self.state == "pilot":
            if self.pilot.frame(f) == "stand":
                self.pilot.leave()
                self.board(self.bridge)
                self.state = "aboard"
            return True
        # paused
        self.keys.update(playing=False)
        scene.clear((0.04, 0.05, 0.06, 1))
        self.ui.new_frame(f)
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((360, 0))
        imgui.begin("Paused", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)
        imgui.text(f"Aboard the {self.titan.capitalize()}: {self.decks[self.deck]}")
        if imgui.button("Back to the decks", (-1, 44)):
            self.board(self.deck)
        if imgui.button("Take the controls", (-1, 40)):
            self.take_controls()
        self.cups.menu()
        rumble.option()
        imgui.end()
        self.ui.render()
        self.keys.end_frame()
        return True

    def finish(self):
        if self.game is not None:
            self.game.finish()
        self.pilot.leave()
        self.keys.pads.bind(None)
        self.keys.pads.playing = False
