"""Mossmere Leap: a side-scrolling platformer on levels generated from a seed (procibattle's platformer
module: the level, its tiles, backdrops, the hero's and the foes' sprites and every sound). Each level is
checked before you play it: a planner jumps it with the same physics, so the goal can always be reached.

The journey goes meadow, cavern, castle, frost and desert, and round again, a little harder each time.
Coins and gems, bonus blocks (bump them from below) and bricks (break them), springs, ladders, moving
platforms, checkpoints, and foes you stomp on (not the spiky ones). Three hearts; a shield takes a hit.

Touch: the arrows on the left (up and down climb ladders), JUMP on the right (hold it to jump higher),
II pauses. Keys: arrows or A/D to run, W/S or up/down to climb, space, Z or K to jump, P to pause.
"""
import math
import random

from andopy_gui import awards, controls, gl, imgui, prizes, procgen, rumble, saves, scene, touch
from andopy_gui.jrpg2d import _cached
from procibattle import platformer as P
from procibattle.names import Names

THEMES = list(P.THEMES)
PLACE = {"meadow": "Meadows", "cavern": "Hollows", "castle": "Keep", "frost": "Peaks", "desert": "Dunes"}
AMBIENT = {"meadow": "amb_forest", "cavern": "amb_cave", "castle": "amb_dungeon", "frost": "amb_wind",
           "desert": "amb_wind"}
SOUNDS = ("jump", "stomp", "bump", "spring", "gem", "coin", "pickup", "hurt", "death_cry", "level_up",
          "rock_break", "splash", "bow_shot", "shield_block", "fail")
TILE = 32               # sheet pixels a tile
VIEW_ROWS = 12.5        # tiles that fit the screen's height
HERO = "knight"
HEARTS = 3
CUPS = awards.Awards("mossmere_leap", [
    awards.Award("goal", "Over the Hills", "Reach the end of a stage", icon="quest"),
    awards.Award("gems", "Every Last Gem", "Find all of a stage's gems", icon="gem"),
    awards.Award("coins", "Magpie", "Pick up 500 coins", icon="coin", goal=500),
    awards.Award("stomp", "Flat Foot", "Stomp on 50 foes", icon="boots", goal=50),
    awards.Award("whole", "Light Step", "Finish a stage without being hurt", icon="health"),
    awards.Award("gentle", "Live and Let Live", "Finish a stage without a stomp", icon="favourite"),
    awards.Award("places", "All Five Lands", "Finish a stage in each of the five lands", icon="map", goal=5),
    awards.Award("far", "A Long Way from Home", "Reach stage 10", icon="home")])

view = gl.window("Mossmere Leap")
ui = imgui.Renderer(view)
pad = touch.layer(view)
left_btn = pad.button((0.0, 0.72, 0.11, 1.0), name="left")
right_btn = pad.button((0.12, 0.72, 0.23, 1.0), name="right")
up_btn = pad.button((0.24, 0.72, 0.31, 0.86), name="up")
down_btn = pad.button((0.24, 0.86, 0.31, 1.0), name="down")
jump_btn = pad.button((0.80, 0.66, 1.0, 1.0), name="jump")
pause_btn = pad.button((0.90, 0.0, 1.0, 0.11), name="pause")
ctl = controls.Controls(view, lock=False)      # touch, or keyboard and mouse (the menu's choice)
ctl.pads.bind({"a": ("@jump", "Jump"), "b": ("@jump", ""), "x": ("@jump", ""), "start": ("@pause", "Pause")})
keys, tapped = ctl.held, ctl.tapped


def col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


def drop(items, item):
    """Takes item out of a list by identity (list.remove compares dicts, slowly)."""
    items[:] = [x for x in items if x is not item]


def clock(t):
    m, s = divmod(max(0.0, t), 60.0)
    return f"{int(m)}:{s:04.1f}"


def big_text(dl, pos, colour, text, size):
    try:
        dl.add_text_font_ptr(imgui.get_font(), size, pos, colour, text)
    except Exception:
        dl.add_text(pos, colour, text)


class Atlas:
    """The theme's tileset (procibattle.platformer.tileset) as one texture: draw(dl, name, ...)."""

    def __init__(self, img, info):
        self.img, self.info = img, info
        self.tex = None

    def uv(self, name):
        t, cols = self.info["tile"], self.info["columns"]
        h, w = self.img.shape[:2]
        r, c = divmod(self.info["index"][name], cols)
        e = 0.5                                 # half a texel in, so the next cell never bleeds in
        return ((c * t + e) / w, 1 - (r * t + e) / h), (((c + 1) * t - e) / w, 1 - ((r + 1) * t - e) / h)

    def draw(self, dl, name, x, y, size, flip=False, tint=0xFFFFFFFF):
        if self.tex is None:
            self.tex = procgen.image_texture(self.img, smooth=False)
        (u0, v0), (u1, v1) = self.uv(name)
        if flip:
            u0, u1 = u1, u0
        dl.add_image(self.tex.id, (x, y), (x + size, y + size), (u0, v0), (u1, v1), tint)

    def frame(self, anim, t):
        a = self.info["animations"][anim]
        i = a["frames"][int(t * a["fps"]) % len(a["frames"])]
        return next(n for n, k in self.info["index"].items() if k == i)


def static_pieces(lv, ts):
    """The level's tiles that never change, drawn once into pieces of at most 1024 pixels (small GPUs):
    [(x, y, Sheet2D)] in sheet pixels. Blocks, bricks and the liquid's surface are drawn each frame."""
    def draw():
        still = P.Level(lv.theme, lv.seed, [["." if ch in "$BU~" else ch for ch in row] for row in lv.grid], [])
        img = P.render_tiles(still, ts)
        return img, {"w": int(img.shape[1]), "h": int(img.shape[0])}
    key = ("platformer", lv.theme, lv.seed, TILE, hash(tuple("".join(r) for r in lv.grid)))
    img, _ = _cached(key, draw)
    out, n = [], 1024
    for y in range(0, img.shape[0], n):
        for x in range(0, img.shape[1], n):
            part = img[y:y + n, x:x + n]
            h, w = part.shape[:2]
            info = {"cell": [w, h], "anchor": [0, 0],
                    "animations": {"idle": {"row": 0, "frames": 1, "fps": 1, "loop": True}}}
            out.append((x, y, procgen.Sheet2D(part.copy(), info)))
    return out


class Game:
    def __init__(self):
        self.state = "menu"
        self.seed = random.randrange(1000)
        self.stage = 0                      # how far along the journey (sets the theme and difficulty)
        self.movers = True
        self.autoplay = False               # the planner plays (the menu's Watch, and tests)
        self.lives, self.score = 3, 0
        self.slot = saves.Slot("mossmere_leap")         # the journey: how far, and with what
        self.loader = None
        self.voices = {}
        self.msg, self.msg_t = "", 0.0
        self.frame = None
        self.t = 0.0

    # ----------------------------------------------------------------- making a level
    @property
    def theme(self):
        return THEMES[self.stage % len(THEMES)]

    def level_seed(self):
        return self.seed * 7 + self.stage

    def start(self, stage=None):
        if stage is not None:
            self.stage = stage
        self.stop_sounds()
        self.loader = procgen.Loader(self.build(), f"Stage {self.stage + 1}: the {PLACE[self.theme].lower()}")
        self.state = "loading"

    def build(self):
        """Makes a level a step at a time: a generator for procgen.Loader."""
        theme, seed = self.theme, self.level_seed()
        out = {}
        yield 0.0, "Laying out the level and trying every jump"
        diff = min(0.8, 0.15 + 0.07 * self.stage)
        lv = P.generate(theme, seed, difficulty=diff, movers=self.movers)
        out["level"] = lv
        out["name"] = f"{Names(seed, 'flowing').word().capitalize()} {PLACE[theme]}"
        yield 0.3, "Painting the tiles"
        ts = P.tileset(theme, TILE, seed % 5)
        out["atlas"] = Atlas(*ts)
        yield 0.35, "Drawing the level"
        out["pieces"] = static_pieces(lv, ts)
        yield 0.45, "Painting the sky"
        out["layers"] = [dict(layer, tex=None) for layer in P.backdrop(theme, 960, 540, seed)]
        yield 0.5, "Drawing the hero (only the first time)"
        out["hero"] = procgen.Sheet2D(*_cached(("platformer-hero", HERO, TILE),
                                               lambda: P.player_sheet(HERO, TILE)))
        foes = {}
        need = sorted({(e["asset"], e["variant"], P.foe_sizes(e)) for e in lv.find("enemy")})
        for k, (asset, variant, size) in enumerate(need):
            yield 0.6 + 0.3 * k / max(1, len(need)), f"Drawing the {variant.replace('_', ' ')}"
            foes[(asset, variant)] = procgen.Sheet2D(*_cached(
                ("platformer-foe", asset, variant, TILE, size),
                lambda a=asset, v=variant, s=size: P.enemy_sheet(a, v, TILE, height=s)))
        out["foe_sheets"] = foes
        yield 0.92, "Making the sounds"
        for name in SOUNDS + (AMBIENT[theme],):
            procgen.sound(name)
        yield 1.0, "Ready"
        return out

    def keep(self, stage, lives, score):
        """Saves how far the journey has got (watching a run isn't one)."""
        if not self.autoplay:
            self.slot.write({"seed": self.seed, "movers": self.movers, "stage": stage, "lives": lives, "score": score},
                            f"Stage {stage + 1}: {PLACE[THEMES[stage % len(THEMES)]]}, score {score:,}")

    def go_on(self):
        """Takes up the saved journey."""
        d = self.slot.read()
        if d:
            self.seed, self.movers, self.lives, self.score = d["seed"], d["movers"], d["lives"], d["score"]
        self.start(d["stage"] if d else 0)

    def begin(self, out):
        """Starts the level build() made."""
        self.__dict__.update(out)
        lv = self.level
        self.dynamic = [(c, r) for r in range(lv.height) for c in range(lv.width) if lv.grid[r][c] in "$B~"]
        self.coins = [dict(e) for e in lv.find("coin")]
        self.gems = [dict(e) for e in lv.find("gem")]
        self.springs = lv.find("spring")
        self.checkpoints = [dict(e, reached=False) for e in lv.find("checkpoint")]
        self.decor = lv.find("decor")
        self.items, self.sparks, self.debris = [], [], []
        self.foes = [P.Foe(e, seed=i) for i, e in enumerate(lv.find("enemy"))]
        self.dead_foes = []
        self.respawn = lv.start
        self.got = {"coins": 0, "gems": 0, "foes": 0}
        self.total = {"coins": len(self.coins) + sum(1 for v in lv.blocks.values() if v == "coin"),
                      "gems": len(self.gems)}
        self.level_t, self.acc = 0.0, 0.0
        self.whole, self.has_foes = True, bool(self.foes)       # not hurt yet: for the achievements
        self.spawn()
        self.state = "play"
        self.say(f"Stage {self.stage + 1}: {self.name}")
        self.keep(self.stage, self.lives, self.score)
        self.voices = {"amb": procgen.play(AMBIENT[self.theme], 0.25, loop=True)}

    def spawn(self):
        """The hero at the last checkpoint reached (or the start), with full hearts."""
        self.body = P.Body(*self.respawn)
        self.hearts, self.shield = HEARTS, False
        self.safe_t, self.hit_t, self.dying = 1.0, 0.0, 0.0
        self.sprung = {}
        self.bot = P.Bot(self.level, self.body)
        self.held = (0, False, 0)
        self.cam = None

    def stop_sounds(self):
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    def sound(self, name, volume=0.6, pitch=1.0):
        procgen.play(name, volume, pitch * random.uniform(0.95, 1.05))

    # ----------------------------------------------------------------- playing
    def controls(self):
        """(move, jump held, climb) from the keys and the touch buttons, or from the planner."""
        if self.autoplay:
            return self.bot.controls()
        move = (1 if (keys & {"right", "d"} or right_btn.held) else 0) - (1 if (keys & {"left", "a"} or left_btn.held)
                                                                          else 0)
        climb = (1 if (keys & {"down", "s"} or down_btn.held) else 0) - (1 if (keys & {"up", "w"} or up_btn.held)
                                                                          else 0)
        jump = bool(keys & {"space", "z", "k", "x"}) or jump_btn.held
        return move, jump, climb

    def step(self, dt):
        """Moves the level on dt seconds, in fixed ticks of the physics."""
        if "p" in tapped or "escape" in tapped or pause_btn.pressed:
            self.paused_from, self.state = self.state, "paused"
            return
        self.msg_t -= dt
        self.acc = min(self.acc + dt, 5 * P.DT)
        while self.acc >= P.DT and self.state == "play":
            self.acc -= P.DT
            self.tick(P.DT)

    def tick(self, dt):
        lv, b = self.level, self.body
        self.t += dt
        self.level_t += dt
        if self.dying > 0:
            self.dying -= dt
            b.vy = min(P.PHYS["fall"], b.vy + P.PHYS["gravity"] * dt * 0.6)
            b.y += b.vy * dt
            if self.dying <= 0:
                self.lose_life()
            return
        self.safe_t = max(0.0, self.safe_t - dt)
        self.hit_t = max(0.0, self.hit_t - dt)
        plats = lv.platforms(self.t)
        move, jump, climb = self.held = self.controls()
        for e in b.step(dt, lv, move, jump, climb, plats):
            self.event(e)
            if self.state != "play" or self.dying > 0:
                return
        self.pickups()
        self.fight(dt)
        for cp in self.checkpoints:
            if not cp["reached"] and b.x >= cp["x"] - 0.3 and abs(b.y - cp["y"]) < 3:
                cp["reached"] = True
                self.respawn = (cp["x"], cp["y"])
                self.say("Checkpoint")
                self.sound("pickup", 0.5, 0.8)
        gx, gy = lv.goal
        if abs(b.x - gx) < 0.8 and abs(b.y - gy) < 1.2:
            self.clear()
        for k in list(self.sprung):
            self.sprung[k] -= dt
            if self.sprung[k] <= 0:
                del self.sprung[k]
        for p in self.sparks + self.debris + self.items:
            p["t"] = p.get("t", 0.0) + dt
        for p in self.debris:
            p["vy"] += 40 * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
        for it in self.items:                    # things out of blocks rise, then hang there
            it["y"] -= max(0.0, 3.0 - it["t"] * 6) * dt
        self.sparks = [p for p in self.sparks if p["t"] < 0.6]
        self.debris = [p for p in self.debris if p["t"] < 1.2]

    def event(self, e):
        lv = self.level
        kind = e[0]
        if kind == "jump":
            self.sound("jump", 0.4)
        elif kind == "spring":
            self.sprung[id(e[1])] = 0.25
            self.sound("spring", 0.6)
            rumble.play("tap")
        elif kind == "bump":
            got = lv.hit_block(e[1], e[2])
            if got is None:
                self.sound("bump", 0.4)
                return
            what, (c, r) = got
            self.score += 10
            if what == "break":
                self.sound("rock_break", 0.5, 1.3)
                rumble.play("tap")
                for k in range(4):
                    self.debris.append({"x": c + 0.25 + 0.5 * (k % 2), "y": r + 0.25 + 0.5 * (k // 2),
                                        "vx": (-3 if k % 2 == 0 else 3) * random.uniform(0.6, 1.2),
                                        "vy": -random.uniform(8, 13)})
            elif what == "coin":
                self.got["coins"] += 1
                self.score += 100
                self.sound("coin", 0.5)
                self.reward("coins")
                self.sparks.append({"kind": "coin", "x": c + 0.5, "y": r - 0.5})
            else:
                self.sound("bump", 0.4)
                self.items.append({"kind": what, "x": c + 0.5, "y": r - 0.1})
        elif kind == "hurt":
            self.hurt(e[1])
        elif kind == "dead":
            if e[1] == "liquid":
                self.sound("splash", 0.6)
            self.die()

    def pickups(self):
        b = self.body
        cx, cy = b.x, b.y - b.h / 2
        for c in list(self.coins):
            if abs(c["x"] - cx) < 0.75 and abs(c["y"] - cy) < 1.0:
                drop(self.coins, c)
                self.got["coins"] += 1
                self.score += 100
                self.sound("coin", 0.4)
                self.reward("coins")
                self.sparks.append({"kind": "coin", "x": c["x"], "y": c["y"]})
        for g in list(self.gems):
            if abs(g["x"] - cx) < 0.8 and abs(g["y"] - cy) < 1.0:
                drop(self.gems, g)
                self.got["gems"] += 1
                self.score += 1000
                self.sound("gem", 0.6)
                self.say("A gem!", 1.5)
        for it in list(self.items):
            if abs(it["x"] - cx) < 0.8 and abs(it["y"] - cy) < 1.1:
                drop(self.items, it)
                if it["kind"] == "heart":
                    self.hearts = min(HEARTS, self.hearts + 1)
                    self.sound("pickup", 0.6)
                else:
                    self.shield = True
                    self.sound("shield_block", 0.5, 1.2)
                    self.say("Shield: it takes the next hit", 2.0)

    def fight(self, dt):
        lv, b = self.level, self.body
        for f in self.foes:
            f.step(dt, lv, b)
            if not f.alive:
                continue
            for s in list(f.shots):
                if abs(s["x"] - b.x) < 0.45 and b.y - b.h < s["y"] < b.y:
                    drop(f.shots, s)
                    self.hurt("shot")
            touch = f.touch(b)
            if touch == "stomp":
                f.alive, f.died = False, 0.0
                self.got["foes"] += 1
                self.score += 200
                b.bounce(13.0 if self.held[1] else 9.0)
                self.sound("stomp", 0.7)
                rumble.play("strike")
                self.reward("stomp")
            elif touch == "hurt":
                self.hurt(f.type)
        for f in self.foes:
            if not f.alive:
                f.died = getattr(f, "died", 0.0) + dt
                if f.body.y > lv.height + 2:
                    f.died = max(f.died, 1.0)
        self.foes = [f for f in self.foes if f.alive or f.died < 1.0]

    def hurt(self, what):
        if self.safe_t > 0 or self.autoplay:
            return
        b = self.body
        if self.shield:
            self.shield = False
            self.sound("shield_block", 0.6)
            rumble.play("block")
        else:
            self.hearts -= 1
            self.whole = False
            self.sound("hurt", 0.6)
            rumble.play("hurt")
            if self.hearts <= 0:
                self.die()
                return
        self.safe_t, self.hit_t = 1.5, 0.3
        b.vy = -9.0
        b.vx = -b.facing * 5.0
        b.on_ground = False

    def die(self):
        if self.autoplay and self.dying <= 0:      # the planner never means to: try that bit again
            self.spawn()
            return
        if self.dying > 0:
            return
        self.sound("death_cry", 0.6, 1.2)
        self.whole = False
        rumble.play("crash")
        self.dying, self.body.vy = 1.2, -14.0

    def lose_life(self):
        if self.lives <= 0:
            prizes.death(self.fallen, self.spawn)
            return
        self.lives -= 1
        self.spawn()
        self.say(f"{self.lives} {'life' if self.lives == 1 else 'lives'} left", 2.0)

    def fallen(self):
        self.lives, self.state = -1, "over"
        self.keep(self.stage, 3, 0)              # the journey may go on from here, the score may not
        self.stop_sounds()
        self.sound("fail", 0.7)

    def clear(self):
        self.state = "clear"
        bonus = max(0, int(300 - self.level_t)) * 10
        self.time_bonus = bonus
        self.score += bonus + 500
        self.keep(self.stage + 1, self.lives, self.score)
        if not self.autoplay:
            self.trophies()
        self.sound("level_up", 0.7)

    def reward(self, what, n=1):
        """Counts towards an achievement (not while the planner plays)."""
        if not self.autoplay:
            CUPS.add(what, n)

    def trophies(self):
        """The achievements a finished stage can bring."""
        CUPS.unlock("goal")
        CUPS.collect("places", self.theme)
        if self.got["gems"] == self.total["gems"] > 0:
            CUPS.unlock("gems")
        if self.whole:
            CUPS.unlock("whole")
        if self.got["foes"] == 0 and self.has_foes:
            CUPS.unlock("gentle")
        if self.stage >= 9:
            CUPS.unlock("far")

    # ----------------------------------------------------------------- drawing
    def camera(self, f, dt):
        lv, b = self.level, self.body
        ts = f.height / VIEW_ROWS
        vw, vh = f.width / ts, f.height / ts
        tx = min(max(b.x - vw * 0.42, 0.0), max(0.0, lv.width - vw))
        ty = min(max(b.y - 1.0 - vh * 0.5, 0.0), max(0.0, lv.height - vh))
        if self.cam is None:
            self.cam = [tx, ty]
        k = min(1.0, dt * 8)
        self.cam[0] += (tx - self.cam[0]) * k
        self.cam[1] += (ty - self.cam[1]) * k
        return ts

    def draw_world(self, f, dt):
        lv, a = self.level, self.atlas
        sky = P.THEMES[self.theme]["sky"][1]
        scene.clear((sky[0] / 255, sky[1] / 255, sky[2] / 255, 1))
        ts = self.camera(f, dt)
        cx, cy = self.cam
        s = ts / TILE
        dl = imgui.get_background_draw_list()

        def at(x, y):
            return (x - cx) * ts, (y - cy) * ts
        # the backdrop, far to near
        for layer in self.layers:
            if layer["tex"] is None:
                layer["tex"] = procgen.image_texture(layer["image"])
            h = f.height
            w = 960 * h / 540
            if layer["speed"] == 0:
                dl.add_image(layer["tex"].id, (0, 0), (f.width, h), (0, 1), (1, 0))
                continue
            off = -((cx * ts * layer["speed"]) % w)
            x = off
            while x < f.width:
                dl.add_image(layer["tex"].id, (x, 0), (x + w, h), (0, 1), (1, 0))
                x += w
        # tiles that never change
        for x, y, piece in self.pieces:
            sx, sy = at(x / TILE, y / TILE)
            if sx < f.width and sx + 1024 * s > 0:
                piece.draw(dl, "idle", sx, sy, s)
        c0, c1 = int(cx) - 1, int(cx + f.width / ts) + 2
        r0, r1 = int(cy) - 1, int(cy + f.height / ts) + 2
        # those that do: blocks, bricks, the liquid's surface
        liquid = a.frame("liquid_top", self.t)
        bonus = a.frame("bonus", self.t)
        for c, r in self.dynamic:
            if c0 <= c <= c1 and r0 <= r <= r1:
                name = {"$": bonus, "B": "brick", "U": "used", "~": liquid}.get(lv.tile(c, r))
                if name:
                    a.draw(dl, name, *at(c, r), ts)
        # scenery and things to collect
        for d in self.decor:
            if c0 <= d["x"] <= c1:
                a.draw(dl, f"decor_{d['name']}", *at(d["x"] - 0.5, d["y"] - 1), ts)
        for e in self.springs:
            if c0 <= e["x"] <= c1:
                a.draw(dl, "spring_1" if id(e) in self.sprung else "spring_0", *at(e["x"] - 0.5, e["y"] - 1), ts)
        for p in lv.platforms(self.t):
            for q in range(int(p.w)):
                part = "platform_l" if q == 0 else ("platform_r" if q == p.w - 1 else "platform_m")
                a.draw(dl, part, *at(p.x + q, p.y), ts)
        for cp in self.checkpoints:
            a.draw(dl, "checkpoint_1" if cp["reached"] else "checkpoint_0", *at(cp["x"] - 0.5, cp["y"] - 1), ts)
        gx, gy = lv.goal
        a.draw(dl, a.frame("goal", self.t), *at(gx - 0.5, gy - 1), ts)
        coin = a.frame("coin", self.t)
        for c in self.coins:
            if c0 <= c["x"] <= c1:
                a.draw(dl, coin, *at(c["x"] - 0.5, c["y"] - 0.5), ts)
        gem = a.frame("gem", self.t)
        for g in self.gems:
            a.draw(dl, gem, *at(g["x"] - 0.5, g["y"] - 0.5 + 0.1 * math.sin(self.t * 3)), ts)
        for it in self.items:
            a.draw(dl, it["kind"], *at(it["x"] - 0.5, it["y"] - 0.5), ts)
        for p in self.sparks:
            fade = col(1, 1, 1, max(0.0, 1 - p["t"] / 0.6))
            a.draw(dl, coin, *at(p["x"] - 0.5, p["y"] - 0.5 - p["t"] * 3), ts, tint=fade)
        for p in self.debris:
            a.draw(dl, "debris", *at(p["x"] - 0.5, p["y"] - 0.5), ts * 0.7)
        # foes and their shots
        for fo in self.foes:
            sh = self.foe_sheets.get((fo.e["asset"], fo.e["variant"]))
            x, y = at(fo.x, fo.y)
            if not (-200 < x < f.width + 200):
                continue
            for shot in fo.shots:
                a.draw(dl, "shot", *at(shot["x"] - 0.5, shot["y"] - 0.5), ts, flip=shot["vx"] < 0)
            if sh is None:
                continue
            if fo.type == "flyer":
                y += sh.info.get("middle", 0.0) * s - 0.45 * ts
            column = 0 if fo.dir > 0 else 1
            if not fo.alive:
                row = "die" if sh.has("die") else "idle"
                sh.draw(dl, row, x, y, s, column, sh.frame_at(row, fo.died), tint=col(1, 1, 1, 1 - fo.died))
            else:
                row = "attack" if fo.type == "shooter" and fo.cool > 1.8 and sh.has("attack") else (
                    "walk" if sh.has("walk") and fo.type != "shooter" else "idle")
                sh.draw(dl, row, x, y, s, column, sh.frame_at(row, self.t + fo.t))
        # the hero
        b = self.body
        x, y = at(b.x, b.y)
        if self.dying > 0:
            row, frame = "die", self.hero.frame_at("die", 1.2 - self.dying)
        else:
            if self.hit_t > 0:
                row = "hit"
            elif b.climbing:
                row = "climb"
            elif not b.on_ground:
                row = "jump" if b.vy < 0 else "fall"
            elif abs(b.vx) > 0.6:
                row = "run"
            elif self.held[2] > 0:
                row = "crouch"
            else:
                row = "idle"
            k = self.t * (abs(b.vx) / 5 if row == "run" else 1.0)
            if row == "climb":
                k = b.y * 1.2
            if row == "jump":
                k = min(0.3, 0.3 - b.vy / P.PHYS["jump"] * 0.3)
            frame = self.hero.frame_at(row, k)
        blink = self.safe_t > 0 and int(self.t * 12) % 2 == 0 and not self.autoplay
        self.hero.draw(dl, row, x, y, s, 0 if b.facing > 0 else 1, frame,
                       tint=col(1, 1, 1, 0.35) if blink else 0xFFFFFFFF)
        if self.shield:
            dl.add_circle((x, y - b.h * ts * 0.5), b.h * ts * 0.62, col(0.5, 0.75, 1, 0.5 + 0.2 * math.sin(self.t * 6)),
                          0, 3)

    def hud(self, f):
        dl = imgui.get_foreground_draw_list()
        a = self.atlas
        k = max(1.0, pad.scale)
        icon = 26 * k
        x, y = 10 * k, 10 * k
        dl.add_rect_filled((x - 6, y - 6), (x + 330 * k, y + icon + 6), col(0, 0, 0, 0.35), 8)
        for i in range(HEARTS):
            a.draw(dl, "heart", x + i * icon, y, icon, tint=0xFFFFFFFF if i < self.hearts else col(0.2, 0.2, 0.2, 0.6))
        x += HEARTS * icon + 4
        if self.shield:
            a.draw(dl, "shield", x, y, icon)
        x += icon + 8
        a.draw(dl, "coin_0", x, y, icon)
        big_text(dl, (x + icon + 2, y + 2), col(1, 1, 1), str(self.got["coins"]), 20 * k)
        x += icon + 50 * k
        a.draw(dl, "gem_0", x, y, icon)
        big_text(dl, (x + icon + 2, y + 2), col(1, 1, 1), f"{self.got['gems']}/{self.total['gems']}", 20 * k)
        x += icon + 56 * k
        big_text(dl, (x, y + 2), col(1, 1, 1), f"x{max(0, self.lives)}", 20 * k)
        big_text(dl, (10 * k, y + icon + 12), col(1, 1, 1, 0.9),
                 f"{self.name}   {clock(self.level_t)}   {self.score:,}", 16 * k)
        lv = self.level
        frac = min(1.0, max(0.0, (self.body.x - lv.start[0]) / max(1.0, lv.goal[0] - lv.start[0])))
        bx, by = 10 * k, y + icon + 36 * k
        dl.add_rect_filled((bx, by), (bx + 200 * k, by + 6 * k), col(0, 0, 0, 0.4), 3)
        dl.add_rect_filled((bx, by), (bx + 200 * k * frac, by + 6 * k), col(1, 0.85, 0.3, 0.9), 3)
        for cp in self.checkpoints:
            cf = (cp["x"] - lv.start[0]) / max(1.0, lv.goal[0] - lv.start[0])
            dl.add_circle_filled((bx + 200 * k * cf, by + 3 * k), 4 * k, col(0.3, 0.9, 0.4) if cp["reached"]
                                 else col(0.7, 0.7, 0.7))
        if self.msg_t > 0:
            w = len(self.msg) * 11 * k
            big_text(dl, (f.width / 2 - w / 2, f.height * 0.2), col(1, 1, 1, min(1.0, self.msg_t)), self.msg, 24 * k)
        if self.autoplay:
            big_text(dl, (f.width / 2 - 60 * k, f.height - 40 * k), col(1, 1, 1, 0.8), "watching a run", 18 * k)
            return
        white = col(1, 1, 1, 0.85)
        if not ctl.touch:                       # keyboard and mouse: no thumbs
            return
        for btn, label in ((left_btn, "<"), (right_btn, ">"), (up_btn, "^"), (down_btn, "v"), (jump_btn, "JUMP"),
                           (pause_btn, "II")):
            x0, y0, x1, y1 = btn.rect()
            c = ((x0 + x1) / 2, (y0 + y1) / 2)
            dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.4, col(1, 1, 1, 0.3 if btn.held else 0.13))
            dl.add_text((c[0] - len(label) * 3.5, c[1] - 7), white, label)

    # ----------------------------------------------------------------- windows
    def menu(self, f):
        centred_window(f, "Mossmere Leap", 440)
        imgui.text_wrapped("Every level is generated from its seed and checked: the goal can always be reached. "
                           "The journey runs through meadows, caverns, a castle, frozen peaks and the dunes.")
        _, self.seed = imgui.input_int("journey seed", self.seed)
        names = [f"{i + 1}: {PLACE[THEMES[i % 5]]}" for i in range(10)]
        _, self.stage = imgui.combo("start at stage", min(self.stage, 9), names)
        _, self.movers = imgui.checkbox("moving platforms", self.movers)
        imgui.text_wrapped("Arrows or A/D run, W/S climb, space jumps (hold it to go higher), P pauses. "
                           "On a phone: the arrows on the left, JUMP on the right. The journey is kept as you go.")
        controls.option(ctl)
        CUPS.menu()
        pick = saves.menu(self.slot, "Play")
        if pick:
            self.lives, self.score, self.autoplay = 3, 0, False
            self.go_on() if pick == "continue" else self.start()
        if imgui.button("Watch a run", (-1, 36)):
            self.lives, self.score, self.autoplay = 3, 0, True
            self.start()
        imgui.end()

    def paused(self, f):
        centred_window(f, "Paused", 300)
        if imgui.button("Resume", (-1, 44)) or "p" in tapped or "escape" in tapped:
            self.state = self.paused_from
        if imgui.button("Restart the level", (-1, 40)):
            self.start()
        if imgui.button("Quit to the menu", (-1, 40)):
            self.stop_sounds()
            self.state = "menu"
        imgui.end()

    def cleared(self, f):
        centred_window(f, f"Stage {self.stage + 1} clear!", 380)
        imgui.text(self.name)
        imgui.text(f"time {clock(self.level_t)}  (bonus {self.time_bonus})")
        imgui.text(f"coins {self.got['coins']} of {self.total['coins']}")
        imgui.text(f"gems {self.got['gems']} of {self.total['gems']}")
        imgui.text(f"foes stomped {self.got['foes']}")
        imgui.separator()
        imgui.text(f"score {self.score:,}")
        if imgui.button("Next stage", (-1, 48)) or "space" in tapped or "return" in tapped:
            self.start(self.stage + 1)
        if imgui.button("Menu", (-1, 36)):
            self.stop_sounds()
            self.state = "menu"
        imgui.end()

    def game_over(self, f):
        centred_window(f, "Game over", 320)
        imgui.text(f"You reached stage {self.stage + 1}.")
        imgui.text(f"score {self.score:,}")
        if imgui.button("Try this stage again", (-1, 44)):
            self.lives, self.score = 3, 0
            self.start()
        if imgui.button("Menu", (-1, 36)):
            self.state = "menu"
        imgui.end()

    def draw(self, f):
        ctl.update(playing=self.state == "play")
        self.frame, was = f, self.state
        dt = min(f.dt, 0.05)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.06, 0.08, 0.1, 1), "Generating the level")
                ctl.end_frame()
                return
            self.begin(self.loader.result)
        if self.state == "play":
            self.step(dt)
        playing = self.state in ("play", "paused", "clear", "over")
        if not playing:
            scene.clear((0.07, 0.09, 0.1, 1))
        ui.new_frame(f)                         # (draw lists exist from here)
        if playing:
            self.draw_world(f, dt if self.state == "play" else 0.0)
            self.hud(f)
        if self.state == was:                   # (the key that opens a window doesn't shut it too)
            {"menu": self.menu, "paused": self.paused, "clear": self.cleared, "over": self.game_over}.get(
                self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()


def centred_window(f, title, width=360):
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((width, 0))
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize)


game = Game()
prizes.levels(lambda: game.clear if game.state in ("play", "paused") and not game.autoplay else None)
gl.run(view, game.draw)
