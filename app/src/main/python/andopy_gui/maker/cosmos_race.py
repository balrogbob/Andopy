"""Racing in a space game: the page where you enter, getting to the course and back, its picture, your hands, and what's
written over it (mode "race").

    game.enter_race(way, league)       # one of u.raceways(place), and 0, 1, 2 or None for a time trial
    game.race                          # what's on: .way, .course, .heat, .league, or None
    game.end_race()                    # back to where you were

Raceway is a part of cosmos_view.Picture, Starter of cosmos_game.Voyage. The rules are procibattle.raceways; the looks
are procibattle.hifi.raceway's.
"""
import math
import random
import threading

import numpy as np

from andopy_gui import hud, imgui, rumble, scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import hifi_view
from andopy_gui.maker.cosmos_art import frame
from procibattle import deepspace as ds
from procibattle import raceways as W
from procibattle.hifi import raceway as looks

add, sub, mul, unit = ds.add, ds.sub, ds.mul, ds.unit
WHITE, DIM, GOLD, RED, BLUE = (238, 244, 248), (160, 182, 196), (255, 214, 120), (255, 110, 84), (130, 200, 255)
GREEN = (140, 240, 170)
AFTER = 3.0  # seconds past the line before you're taken back
MODEL = {"circuit": "car"}

_SKIN_VS = """#version 300 es
layout(location = 0) in vec3 at;
layout(location = 1) in vec2 uv;
uniform mat4 model, view, projection;
out vec2 v_uv;
out vec3 v_eye;
void main() {
    vec4 p = model * vec4(at, 1.0);
    v_uv = uv;
    v_eye = p.xyz;
    gl_Position = projection * view * p;
}
"""
_SKIN_FS = """#version 300 es
precision highp float;
in vec2 v_uv;                                       // metres along it, and how far round (0 to 1)
in vec3 v_eye;
uniform vec3 colour;
uniform float time, cells, around;                  // cells round it, metres round it
uniform vec3 hits[4];                               // where it's just been touched: along, round, how fresh
out vec4 frag;
float hexes(vec2 p) {                               // near 1 on the edges of six-sided cells
    vec2 s = vec2(1.0, 1.7320508), a = mod(p, s) - s * 0.5, b = mod(p - s * 0.5, s) - s * 0.5;
    vec2 q = dot(a, a) < dot(b, b) ? a : b;
    q = abs(q);
    return max(q.x, dot(q, s * 0.5)) * 2.0;
}
void main() {
    float far = length(v_eye);
    vec3 n = normalize(cross(dFdx(v_eye), dFdy(v_eye)));
    float rim = 1.0 - abs(dot(n, v_eye) / max(far, 0.01));
    float cell = around / cells;
    vec2 q = vec2(v_uv.y * cells, v_uv.x / cell);
    float w = clamp(fwidth(q.y) * 1.5, 0.02, 1.0);
    float line = smoothstep(0.93 - w, 0.96, hexes(q)) * clamp(1.0 - far / 260.0, 0.0, 1.0) / (1.0 + 8.0 * w);
    float run = pow(0.5 + 0.5 * sin(v_uv.x * 0.035 - time * 5.0), 24.0);
    float light = 0.030 + 0.16 * pow(rim, 5.0) * clamp(1.0 - far / 1500.0, 0.15, 1.0) + 0.24 * line + 0.05 * run;
    light *= clamp((far - 1.0) / 10.0, 0.25, 1.0);
    for (int i = 0; i < 4; i++) {
        vec2 d = vec2(v_uv.x - hits[i].x, (fract(v_uv.y - hits[i].y + 0.5) - 0.5) * around);
        float r = length(d);
        light += hits[i].z * (0.9 * exp(-r * r / 30.0) + 0.7 * line * exp(-r / 14.0));
    }
    frag = vec4(colour * light, 0.0);
}
"""


class Skin:
    """The forcefield round a tube, on the GPU: light that's added to what's behind it."""

    def __init__(self, points, uv, colour, r):
        n, m = points.shape[:2]
        self.shader = scene.Shader(_SKIN_VS, _SKIN_FS)
        self.colour, self.around = colour, 2 * math.pi * r
        self.cells = max(6, round(self.around / 6.0))
        k = np.arange(n * m, dtype=np.uint32).reshape(n, m)
        a, b, c, d = (x.ravel() for x in (k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]))
        idx = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]).astype(np.uint32)
        v = np.concatenate([points, uv], 2).astype(np.float32).reshape(-1, 5)
        self.many = idx.size
        self.vao, self.buffers = g.glGenVertexArrays(1), g.glGenBuffers(2)
        g.glBindVertexArray(self.vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, self.buffers[0])
        g.glBufferData(g.GL_ARRAY_BUFFER, v, g.GL_STATIC_DRAW)
        for loc, many, at in ((0, 3, 0), (1, 2, 12)):
            g.glEnableVertexAttribArray(loc)
            g.glVertexAttribPointer(loc, many, g.GL_FLOAT, g.GL_FALSE, 20, at)
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, self.buffers[1])
        g.glBufferData(g.GL_ELEMENT_ARRAY_BUFFER, idx, g.GL_STATIC_DRAW)
        g.glBindVertexArray(0)

    def draw(self, look, M, near, far, time, hits):
        s = self.shader.use()
        s.set("model", np.asarray(M, np.float32))
        s.set("view", look.view)
        s.set("projection", look.projection(near, far))
        s.set("colour", self.colour)
        s.set("time", time % 1000.0)
        s.set("cells", float(self.cells))
        s.set("around", self.around)
        for i in range(4):
            s.set(f"hits[{i}]", hits[i] if i < len(hits) else (0.0, 0.0, 0.0))
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(False)
        g.glDisable(g.GL_CULL_FACE)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_ONE, g.GL_ONE)
        g.glBindVertexArray(self.vao)
        g.glDrawElements(g.GL_TRIANGLES, self.many, g.GL_UNSIGNED_INT, 0)
        g.glBindVertexArray(0)
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(True)

    def delete(self):
        g.glDeleteBuffers(self.buffers)
        g.glDeleteVertexArrays([self.vao])


class On:
    """A race that's on, or being got ready."""

    def __init__(self, way, league, back):
        self.way, self.league, self.back = way, league, back
        self.course = self.heat = self.skin = self.shape = self.trouble = None
        self.made, self.things, self.hits = [], [], []
        self.at, self.axes, self.low, self.body = None, np.eye(3), 0.0, -1
        self.ahead = self.top = None  # (the camera's, which lags)
        self.done, self.words, self.lap_t, self.lap_words, self.wrong = 0.0, "", 0.0, "", 0.0

    def close(self):
        for t, _ in self.things:
            t.delete()
        if self.skin is not None:
            self.skin.delete()
        self.things, self.skin = [], None


# --------------------------------------------------------------------------- how it's drawn
class Raceway:
    """What a Picture has of it."""

    def _race_matrix(self, race, eye, p=(0.0, 0.0, 0.0)):
        """Of something at p in a course's axes. eye: where the camera is in them."""
        M = np.eye(4)
        if race.body >= 0:
            T, e, scale = self.on
            M[:3, :3] = T[:3, :3] @ race.axes * scale
            q = race.axes @ np.asarray(p, float) + race.axes[:, 1] * race.low - e
            M[:3, 3] = T[:3, :3] @ q * scale
        else:
            M[:3, 3] = np.asarray(p, float) - eye
        return M

    def _racing(self, game):
        """The course and those on it."""
        race, t = game.race, self.time
        if race.heat is None or race.body >= 0 and self.on is None:
            return
        eye, h = game.race_eye, race.heat
        for thing, mid in race.things:
            self.outs.append((thing, self._race_matrix(race, eye, mid)))
        what = MODEL.get(race.course.kind, "ship")
        F = self._race_matrix(race, eye)
        for r in h.racers:
            p, ahead, up = h.pose(r)
            far = float(np.linalg.norm(p - eye))
            if far > 2600 or r is h.me and game.view == "cockpit":
                continue
            m = self.store.best(("racer", what, r.paint), self.much(9.4 if what == "ship" else 5.0, far), 2.0)
            side = np.cross(up, ahead)
            M = F @ frame(side, up, ahead, p)
            if m is not None:
                self.outs.append((m.things["body"], M))
                jets, lights = m.made.jets, m.made.lights
            else:
                jets, lights = (), ()
            if what == "ship" and far < 120:  # (the field's own light on it)
                self.lamps.append((M[:3, 3] + M[:3, 1] * 5.0 - M[:3, 2] * 4.0, (1.5, 1.6, 1.7), 16.0))
            if h.time > -W.LIGHTS / 2 and what == "ship":
                k = 0.35 + 0.65 * min(1.0, r.going / r.top) + (0.7 if r.boosting else 0.0)
                hue = (1.0, 0.62, 0.22) if r.boosting else (0.35, 0.65, 1.0)
                for j in jets:
                    a = M[:3, 3] + M[:3, :3] @ np.asarray(j, float)
                    b = a - M[:3, 2] * k * (3.6 + 0.5 * math.sin(t * 90 + r.paint))
                    if far < 900:
                        self.glow.streak(tuple(a), tuple(b), 0.36, mul(hue, 1.1 * k))
                    self.glow.dot(tuple(a), 0.8 + 0.5 * k + far * 0.002, mul(hue, 0.55 * k))
            elif what == "car" and far < 500:
                for at, c in lights:
                    self.glow.dot(tuple(M[:3, 3] + M[:3, :3] @ np.asarray(at, float)), 0.3, mul(c, 0.8))

    def _race_shell(self, game, look, a, b):
        race = game.race
        if race is not None and race.skin is not None and game.mode == "race" and (race.body < 0 or self.on):
            race.skin.draw(look, self._race_matrix(race, game.race_eye), a, b, self.time, race.hits)


# --------------------------------------------------------------------------- for the game
class Starter:
    """What a Voyage has of it."""
    race, race_eye, race_map = None, np.zeros(3), None

    # ------------------------------------------------------------------ getting there
    def race_place(self):
        """Where you'd be entering a race from; or None."""
        if self.mode not in ("fly", "foot", "deck") or self.mode == "fly" and not self.parked:
            return None
        p = self.u.places.get(self.u.you.place)
        if self.land is not None and self.mode != "fly" and (p is None or not p.dock):
            p = next((q for q in self.land.towns if math.dist(q.way, self.land.up) * self.land.R < 2500.0), None)
        return p

    def enter_race(self, way, league=0):
        """Takes you to a course: whether you're going."""
        u, p = self.u, self.race_place()
        if self.race is not None or p is None or self.land is not None and self.land.mech is not None:
            return False
        if league is not None and not u.race_entry(way, league):
            self.sound("ui_error", 0.3)
            return False
        self.save()
        self.race = race = On(way, league, (self.mode, self.view, p.id, league))
        self.shut()
        land = self.land if way["kind"] in ("pipe", "circuit") else None
        if way["kind"] in ("pipe", "circuit") and land is None:
            self.race = None
            return False
        if land is not None:
            race.body = land.body
        space = self.sc.space
        a = race, p, land, space, u.you.name, u.racing()
        threading.Thread(target=self._race_made, args=a, daemon=True).start()
        self.sound("ui_confirm", 0.4)
        self._dim(self._race_ready, "The course")
        return True

    def _race_made(self, race, p, land, space, name, kept):
        """(In a thread.)"""
        try:
            way = race.way
            there = None
            if land is not None:
                sea = land.sea
                city = p.has.get("city")
                near = math.sqrt(city["km2"] / math.pi) * 1000 * 1.25 if city else 420.0
                reach = 620.0 if way["kind"] == "circuit" else 1250.0

                def high(d):
                    h = land.high(d)
                    return max(h, 0.0) if sea else h

                at = W.spot(way, tuple(p.way), high, land.R, reach, near)
                race.axes, race.low, there = W.ground(at, high, land.R)
            race.course = c = W.Course(way["kind"], way["seed"], there)
            if land is None:
                race.at = W.stage(space, way, p.at, c)
            race.made = [(s.arrays(), mid) for mid, s in looks.parts(c)]
            if c.track is None:
                race.shape = looks.shell(c)
            race.heat = W.Heat(c, league=race.league or 0, paint=kept["paint"], name=name, seed=kept["ran"],
                               trial=race.league is None)
        except Exception as e:  # (said, and you're where you were)
            race.trouble = e
            raise

    def _race_ready(self):
        """While it's dark: False till it's all there."""
        race = self.race
        if race.trouble is not None:
            self.race = None
            self.note("The course is closed today", False)
            if race.league is not None:
                self.u.you.money += W.LEAGUES[race.league][1]
            return None
        if race.heat is None:
            return False
        if race.made:
            a, mid = race.made.pop()
            race.things.append((hifi_view.Thing(a), mid))
            return False
        if race.shape is not None:
            race.skin = Skin(*race.shape, looks.FIELD[race.course.kind], race.course.r)
            race.shape = None
            return False
        what = MODEL.get(race.course.kind, "ship")
        if self.mode != "race":
            self.mode, self.view, self.near, self.talking, self.aim = "race", "chase", None, None, [0.0, 0.0]
            self.eye()
        if self.pic.store.need([("racer", what, r.paint, 0.2) for r in race.heat.racers]) < 1.0:
            return False
        if race.body >= 0 and self.pic.pv is not None and self.pic.pv.ready < 0.9:
            return False
        self.say(race.way["name"], 3.0)
        return None

    def _race_flat(self, p):
        """A place on the course, in the planet's own axes."""
        race = self.race
        return tuple((race.axes @ np.asarray(p, float) + race.axes[:, 1] * race.low).tolist())

    def _race_cam(self):
        """For eye(): as it gives them."""
        race = self.race
        h = race.heat
        r = h.me
        p, ahead, up = h.pose(r)
        side = np.cross(up, ahead)
        car = race.course.track is not None
        if self.view == "cockpit":
            eye = p + (up * 0.98 + ahead * 0.05 if car else up * 0.86 + ahead * 0.1)
            a, b, fov = ahead, up, 78.0
        else:
            if race.ahead is None:
                race.ahead, race.top = ahead.copy(), up.copy()
            a, b = race.ahead, race.top
            back, high = (6.6, 2.0) if car else (13.5, 3.3)
            if h.time < 0:  # (round to behind it, while the lamps come on)
                k = max(0.0, -h.time - 1.0) / (W.LIGHTS - 1.0)
                w = 2.6 * k * k
                a = a * math.cos(w) + side * math.sin(w)
            eye = p - a * back + b * high
            if not car:  # (never outside the tube)
                q, t, left, top = race.course.at(r.s - back)
                d = eye - q
                x, y = float(d @ left), float(d @ top)
                far = math.hypot(x, y)
                edge = race.course.r - 0.8
                if far > edge:
                    eye = eye - (left * x + top * y) * (1.0 - edge / far)
            fov = 66.0 + 16.0 * min(1.3, r.going / race.course.top) + (5.0 if r.boosting else 0.0)
        if self.shake > 0:
            a = a + np.array([random.random() - 0.5 for _ in range(3)]) * 0.03 * self.shake
        a = a / np.linalg.norm(a)
        self.race_eye = eye
        if race.body >= 0:
            return (*self._on_foot_eye(self._race_flat(eye), tuple((race.axes @ a).tolist()),
                                       tuple((race.axes @ b).tolist())), fov)
        sc = self.sc
        self.eye_at = sc.space.move(race.at, tuple(eye.tolist()))
        return sc.space.look(sc.ship.at, self.eye_at), tuple(a.tolist()), tuple(b.tolist()), fov

    # ------------------------------------------------------------------ driving
    def _race_hands(self, dt):
        c = self.ctl
        dx, dy = self._turning()
        x, z = self._moves()
        rise = float(c.down("r", "prior")) - float(c.down("c", "next"))
        for i, v in ((0, dx * 2.0), (1, dy * 2.0)):
            self.aim[i] = max(-1.0, min(1.0, self.aim[i] + v))
        k = math.exp(-dt * 3.0)
        self.aim = [v * k for v in self.aim]
        touch = c.touch and not c.pads.active
        if touch:  # (a thumb steers, and she goes by herself)
            rise, z = -z if self.race.course.kind in ("reef", "flare") else 0.0, 1.0
        brake = self.btn["b"].held or c.down("ctrl_l", "ctrl_r") or c.locked and 3 in c.buttons
        go = 1.0 if self.btn["a"].held or c.locked and 1 in c.buttons else max(0.0, z)
        self.acts.update(steer=max(-1.0, min(1.0, x + self.aim[0])), lift=max(-1.0, min(1.0, rise - self.aim[1])),
                         throttle=0.0 if brake else go, brake=1.0 if brake else max(0.0, -z),
                         boost=c.down("shift_l", "shift_r") or self.btn["d"].held,
                         hop=c.tap("space") or "c" in self.hits, hand=c.down("space") or self.btn["d"].held)
        self.reins.feed(self.acts, dt)
        if self.race.done and c.tap("e", "space", "return"):
            self.race.done = max(self.race.done, AFTER)

    def can_race(self, what):
        """Whether a thing in the help, or a button, does anything on this course."""
        kind = self.race.course.kind if self.race.course is not None else ""
        only = {"boost": ("reef", "flare", "pipe"), "hop": ("pipe",), "handbrake": ("circuit",),
                "up, down": ("reef", "flare")}
        return kind in only.get(what, (kind,))

    def _race_live(self, dt):
        race, a = self.race, self.acts
        h = race.heat
        if self.then is not None or h is None:
            return
        was, left = h.light, min(dt, 0.1)
        hop = a.get("hop", False)
        while left > 1e-6:
            step = min(left, 1 / 60)
            h.step(step, a.get("steer", 0.0), a.get("lift", 0.0), a.get("throttle", 0.0), a.get("brake", 0.0),
                   a.get("boost", False), hop, float(a.get("hand", False)))
            left, hop = left - step, False
        if h.light != was and h.light:
            self.sound("start_beep", 0.45)
        for e in h.take():
            self._race_event(*e)
        _, ahead, up = h.pose(h.me)
        if race.ahead is not None:
            k, j = min(1.0, dt * 8.0), min(1.0, dt * (9.0 if h.me.pipe else 5.0))
            race.ahead = race.ahead + (ahead - race.ahead) * k
            race.top = race.top + (up - race.top) * j
            for v in (race.ahead, race.top):
                v /= max(1e-6, float(np.linalg.norm(v)))
        race.hits = [(s, a, f - dt * 1.8) for s, a, f in race.hits if f > dt * 1.8]
        race.lap_t = max(0.0, race.lap_t - dt)
        race.wrong = max(0.0, race.wrong - dt)
        if h.me.finished is not None:
            race.done += dt
            if race.done > AFTER:
                self._dim(self.end_race)

    def _race_event(self, k, r=None, *more):
        race = self.race
        h = race.heat
        me = r is h.me
        far = 1.0
        if r is not None and not me:
            gap = abs(h.progress(r) - h.progress(h.me)) % race.course.length
            far = min(gap, race.course.length - gap)
            if far > 180 and k != "finish":
                return
            far = 1.0 / (1.0 + far / 25.0)
        if k == "go":
            self.say("Go", 1.2)
            self.sound("start_go", 0.5)
        elif k == "lap" and me:
            n, t = more
            race.lap_t, best = 4.0, self.u.racing()["best"].get(race.way["id"])
            race.lap_words = f"Lap {n}: {clock(t)}" + (f"   ({t - best:+.2f})" if best else "")
            self.sound("ui_confirm", 0.4)
        elif k == "finish" and me:
            race.done, race.words = 0.01, f"{nth(more[0])} of {len(h.racers)}" if race.league is not None else "Home"
            self.say(race.words, 4.0)
            self.sound("quest_complete" if more[0] <= 3 else "ui_confirm", 0.5)
        elif k == "ring":
            self.sound("shield_up", 0.35 * far, 1.5)
            if me:
                rumble.pulse(0.15, 0.4)
        elif k in ("wall", "block", "bump"):
            hard = min(1.0, (more[0] if more else 40.0) / 40.0)
            self.sound("car_crash" if k != "wall" or race.course.track is not None else "shield_hit",
                       (0.12 + 0.35 * hard) * far, 1.1 - 0.3 * hard)
            if k == "wall" and race.skin is not None:
                x, y = r.spread()
                race.hits = race.hits[-3:] + [(r.s % race.course.length, math.atan2(x, -y) / (2 * math.pi) % 1.0,
                                               0.35 + 0.65 * hard)]
            if me:
                self.shake = max(self.shake, 0.25 + 0.6 * hard)
                rumble.pulse(0.1 + 0.2 * hard, 0.3 + 0.6 * hard)
        elif k == "hop" and me:
            self.sound("jump", 0.4)
        elif k == "land" and me:
            self.sound("lever", 0.3, 0.8)
        elif k == "wrong_way" and me:
            race.wrong = 1.0

    def end_race(self):
        """The race is over for you, one way or another: what it paid, and back to where you were."""
        race = self.race
        if race is None:
            return None
        h, u = race.heat, self.u
        me = h.me if h is not None else None
        place = me.place if me is not None and me.finished is not None else 0
        best = me.best_lap if me is not None else None
        old = u.racing()["best"].get(race.way["id"])
        got = u.race_done(race.way, race.league, place, best)
        self.mode, self.view = race.back[:2]
        self.race, self.aim, self.near = None, [0.0, 0.0], None
        race.close()
        if not place:
            return None
        words = []
        if race.league is not None:
            words.append(f"{nth(place)} of {len(h.racers)}, in {clock(me.finished)}." +
                         (f" The prize is {got:,} credits.".replace(",", " ") if got else " No prize for that."))
            if place == 1:
                self.did("race")
                if race.league == 2:
                    self.did("grandprix")
                if race.course.kind == "flare":
                    self.did("flare")
        words.append(f"Your best lap: {clock(best)}" + (", the best you've done here." if old is None or best < old else
                                                        f". Your record here is {clock(old)}."))
        self.did("raced")
        self.reading, self.state = [race.way["name"], " ".join(words), None], "read"
        self.save()
        return None

    # ------------------------------------------------------------------ what's written over it
    def _hud_race(self, dl, f, k):
        race, w, h = self.race, f.width, f.height
        heat = race.heat
        if heat is None:
            return
        c, me = race.course, heat.me
        left, down = self.top(k)
        if race.league is not None:
            hud.text(dl, (left, down + 12 * k), WHITE, nth(me.place), 34 * k)
            hud.text(dl, (left, down + 50 * k), DIM, f"of {len(heat.racers)}", 13 * k)
        hud.text(dl, (left, down + 70 * k), WHITE, f"Lap {min(heat.laps, me.laps + 1)} of {heat.laps}", 16 * k)
        now = max(0.0, heat.time - me.lap_start)
        hud.text(dl, (left, down + 92 * k), GOLD, clock(now), 16 * k)
        best = self.u.racing()["best"].get(race.way["id"])
        if me.best_lap or best:
            hud.text(dl, (left, down + 113 * k), DIM, f"best {clock(min(v for v in (me.best_lap, best) if v))}",
                     12.5 * k)
        # those round you
        y = down + 138 * k
        if race.league is not None:
            order = heat.standings()
            i = order.index(me)
            show = order[:3] + [r for r in order[max(3, i - 1):i + 2]]
            for r in show:
                gap = (heat.progress(r) - heat.progress(me)) / max(30.0, me.going or 0.0)
                words = f"{r.place}  {r.name}" + ("" if r is me or heat.time < 1 else f"  {gap:+.1f}")
                x0, y0 = left, y + 2 * k
                main, other = looks.JOBS[r.paint][:2]
                for j, q in enumerate((main, other)):
                    dl.add_rect_filled((x0 + j * 5 * k, y0), (x0 + (j + 1) * 5 * k, y0 + 11 * k), hud.col(
                        tuple(int(255 * v**0.45) for v in q), 1.0))
                hud.text(dl, (left + 15 * k, y), GOLD if r is me else WHITE, words, 12.5 * k)
                y += 17 * k
        # how fast, and what's left
        right = self.right(k)
        if self.ctl.touch:
            right = self.btn["h"].rect()[0] - 10 * k
        yy = h - 60 * k if not self.ctl.touch else 100 * k
        text = f"{me.speed * 3.6:.0f} km/h"
        tw = imgui.calc_text_size(text)[0] * 26 * k / max(1.0, imgui.get_font_size())
        hud.text(dl, (right - tw, yy), WHITE, text, 26 * k)
        if c.track is None:
            self.bar(dl, right - 190 * k, yy + 34 * k, 138 * k, me.energy, GOLD if me.boosting else BLUE, "Boost", k)
        end, down = self.over(k)
        self._race_chart(dl, race, (end - 134 * k, down + 14 * k), 134 * k, k)
        if heat.time < 0.8:
            for i in range(4):
                on = i < heat.light and heat.time < 0
                hue = GREEN if heat.time >= 0 else (255, 180, 60) if on else (40, 48, 56)
                dl.add_circle_filled((w / 2 + (i - 1.5) * 34 * k, h * 0.24), 11 * k, hud.col(hue, 0.95))
        if race.lap_t > 0:
            hud.text(dl, (w / 2, h * 0.20), WHITE, race.lap_words, 20 * k, centre=True, alpha=min(1.0, race.lap_t))
        if race.wrong > 0:
            hud.text(dl, (w / 2, h * 0.30), RED, "Wrong way", 22 * k, centre=True)
        self._race_ahead(dl, f, k, race)

    def _race_ahead(self, dl, f, k, race):
        """The way the course bends next: chevrons."""
        c, me = race.course, race.heat.me
        if c.track is not None or race.heat.time < 0:
            return
        s = me.s + me.going * 1.3
        x = y = 0.0
        for j in range(5):
            a, b, _ = c.turn(s + j * 25)
            x, y = x + a / 5, y + b / 5
        hard = math.hypot(x, y) * 300
        if hard < 0.55:
            return
        n = 1 + min(2, int(hard / 0.7))
        a = math.atan2(y, x)
        if me.pipe:  # (as it is from where you are on it)
            a = math.atan2(-x * math.sin(me.a) + y * math.cos(me.a), x * math.cos(me.a) + y * math.sin(me.a))
        dx, dy = -math.cos(a), -math.sin(a)
        for j in range(n):
            q = (f.width / 2 + dx * (80 + 16 * j) * k, f.height * 0.46 + dy * (80 + 16 * j) * k)
            p = [(q[0] - dx * 8 * k - dy * e * 13 * k, q[1] - dy * 8 * k + dx * e * 13 * k) for e in (-1, 1)]
            dl.add_polyline([p[0], q, p[1]], hud.col(GOLD if n < 3 else RED, 0.8), 3.0 * k)

    def _race_chart(self, dl, race, at, wide, k):
        """The course from above, and everybody on it."""
        p = race.course.p[:, [0, 2]]
        low, high = p.min(0), p.max(0)
        scale = wide / max(high - low)
        mid = (low + high) / 2

        def put(q):  # (as from above: +x is to the left of +z)
            return at[0] + wide / 2 - (q[0] - mid[0]) * scale, at[1] + wide / 2 - (q[1] - mid[1]) * scale

        step = max(1, len(p) // 140)
        line = [put(q) for q in p[::step]]
        dl.add_polyline(line + line[:1], hud.col((8, 12, 18), 0.7), 5.0 * k)
        dl.add_polyline(line + line[:1], hud.col((150, 175, 190), 0.9), 1.8 * k)
        if race.heat is None:
            return
        for r in sorted(race.heat.racers, key=lambda r: r is race.heat.me):
            q = race.heat.pose(r)[0]
            me = r is race.heat.me
            c = GOLD if me else tuple(int(255 * v**0.45) for v in looks.JOBS[r.paint][0])
            dl.add_circle_filled(put((q[0], q[2])), (4.2 if me else 2.6) * k, hud.col(c, 1.0))

    # ------------------------------------------------------------------ pages
    def _race_pages(self):
        if self.mode == "race":
            return [("Race", self.page_racing), ("Options", self.page_options)]
        return [("Racing", self.page_races)] if self.u.raceways(self.race_place()) else []

    def page_racing(self, f):
        """While you're at it."""
        race = self.race
        imgui.text_wrapped(f"{race.way['name']}: {W.TITLES[race.way['kind']].lower()}, " + (
            f"{W.LEAGUES[race.league][0]}." if race.league is not None else "against the clock."))
        if imgui.button("Give up, and go back"):
            self.shut()
            self._dim(self.end_race)
        if race.league is not None:
            imgui.text_disabled("Your fee isn't given back.")

    def page_races(self, f):
        u, p = self.u, self.race_place()
        kept = u.racing()
        imgui.text_wrapped("Everybody has the same machine, and nobody has a gun. Rings and strips fill your boost, "
                           "and so does following close behind somebody. The fee's for the loan of it.")
        gold = (1.0, 0.85, 0.5, 1.0)
        imgui.text_colored(gold, "Your colours")
        dl = imgui.get_window_draw_list()
        k = max(1.0, imgui.get_font_size() / 13.0)
        for i, (a, b, c, _) in enumerate(looks.JOBS):
            if i % 8:
                imgui.same_line()
            x, y = imgui.get_cursor_screen_pos()
            if imgui.invisible_button(f"##paint{i}", (52 * k, 22 * k)):
                kept["paint"] = i
                self.sound("ui_click", 0.3)
            for x0, x1, q in ((0, 0.5, a), (0.5, 0.56, c), (0.56, 1.0, b)):
                dl.add_rect_filled((x + 50 * k * x0, y), (x + 50 * k * x1, y + 20 * k), hud.col(
                    tuple(int(255 * v**0.45) for v in q), 1.0))
            if kept["paint"] == i:
                dl.add_rect((x - 2, y - 2), (x + 50 * k + 2, y + 20 * k + 2), hud.col(GOLD, 1.0), 2.0, 2.5 * k)
        on = self.land is not None and self.land.mech is not None
        for way in u.raceways(p):
            imgui.push_id(way["id"])
            imgui.separator()
            best = kept["best"].get(way["id"])
            imgui.text_colored(gold, way["name"])
            imgui.same_line()
            imgui.text_disabled(f"{W.TITLES[way['kind']]}" + (f", your best lap {clock(best)}" if best else ""))
            imgui.text_wrapped(ABOUT[way["kind"]])
            for i, (name, fee, prizes, _) in enumerate(W.LEAGUES):
                why = u.race_league(i)
                imgui.begin_disabled(bool(why) or u.you.money < fee or on)
                if imgui.button(f"{name}: {fee:,} credits".replace(",", " ")):
                    self.enter_race(way, i)
                imgui.end_disabled()
                imgui.same_line()
                imgui.text_disabled(why or "prizes " + ", ".join(f"{q:,}".replace(",", " ") for q in prizes))
            imgui.begin_disabled(on)
            if imgui.button("Against the clock: free"):
                self.enter_race(way, None)
            imgui.end_disabled()
            imgui.pop_id()
        if on:
            imgui.text_disabled("Get out of what you're driving first.")


ABOUT = {"reef": "A tube of forcefield, kilometres of it, and rocks the size of hills that somebody "
                 "drilled it through.",
         "flare": "A tube of forcefield so near the star that there isn't a dark side to anything.",
         "pipe": "Antigrav holds you to the inside of a pipe, all the way round. Hop across it, and mind the blocks.",
         "circuit": "Four wheels, a road, and the ground."}


def nth(n):
    end = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{end}"


def clock(t):
    return f"{int(t // 60)}:{t % 60:05.2f}" if t is not None else "-"


__all__ = ["On", "Raceway", "Skin", "Starter"]
