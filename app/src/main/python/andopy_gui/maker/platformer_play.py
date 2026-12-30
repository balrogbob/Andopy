"""Plays a platformer project (mode "platformer"): its levels in turn, each worth up to three stars (reaching the
goal, every gem, most of the coins).

    from andopy_gui.maker import platformer_play
    game = platformer_play.Platformer(project, view, ui)
    gl.run(view, game.frame)

Touch: the arrows on the left (up and down climb ladders), JUMP on the right (hold it to jump higher). Keys: arrows
or A/D run, W/S climb, space, Z or K jumps, P pauses, Esc opens the menu. Stomp on foes (not the spiky ones), bump
bonus blocks from below, break bricks, ride platforms and springs; a shield takes a hit.

Scripts may have these hooks, called with this Platformer (game.run is the platformer.Run: body, hearts, lives,
score, got, foes, level, hurt(), spawn()): on_start(game), on_level(game, level), on_coin(game, count),
on_gem(game, count), on_stomp(game, foe), on_hurt(game, by), on_die(game, by), on_checkpoint(game),
on_level_won(game, stars), on_lost(game), on_update(game, dt), on_won(game) once every level is won, and
on_save(game) and on_load(game, data). game.say(text) puts up a line, game.flags is a dict of the script's own
that's saved.
"""

import math
import random

from andopy_gui import imgui, prizes, procgen, scene
from andopy_gui.jrpg2d import _cached
from andopy_gui.maker import platformer, stages, together
from procibattle import platformer as P

AMBIENT = {"meadow": "amb_forest", "cavern": "amb_cave", "castle": "amb_dungeon", "frost": "amb_wind",
           "desert": "amb_wind"}
SOUNDS = ("jump", "stomp", "bump", "spring", "gem", "coin", "pickup", "hurt", "death_cry", "level_up",
          "rock_break", "splash", "bow_shot", "shield_block", "fail")
TILE = 32                                  # sheet pixels a tile
VIEW_ROWS = 12.5                           # tiles that fit the screen's height
BACK_W, BACK_H = 960, 540                  # the backdrop's layers
WHITE = 0xFFFFFFFF


def _col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


class Atlas:
    """A theme's tileset (procibattle.platformer.tileset) as one texture: draw(dl, name, x, y, size)."""

    def __init__(self, theme, seed=0):
        self.img, self.info = P.tileset(theme, TILE, seed % 5)
        self.names = {k: n for n, k in self.info["index"].items()}
        self.tex, self._uv = None, {}

    def uv(self, name):
        if name not in self._uv:
            t, cols = self.info["tile"], self.info["columns"]
            h, w = self.img.shape[:2]
            r, c = divmod(self.info["index"][name], cols)
            e = 0.5                             # half a texel in, so the next cell never bleeds in
            self._uv[name] = (((c * t + e) / w, 1 - (r * t + e) / h),
                              (((c + 1) * t - e) / w, 1 - ((r + 1) * t - e) / h))
        return self._uv[name]

    def draw(self, dl, name, x, y, size, flip=False, tint=WHITE):
        if self.tex is None:
            self.tex = procgen.image_texture(self.img, smooth=False)
        (u0, v0), (u1, v1) = self.uv(name)
        if flip:
            u0, u1 = u1, u0
        dl.add_image(self.tex.id, (x, y), (x + size, y + size), (u0, v0), (u1, v1), tint)

    def frame(self, anim, t):
        """The name of an animation's cell at a time."""
        a = self.info["animations"][anim]
        return self.names[a["frames"][int(t * a["fps"]) % len(a["frames"])]]


def pieces(lv, atlas):
    """The level's tiles that never change, drawn once into pieces of at most 1024 pixels (small GPUs):
    [(x, y, Sheet2D)] in sheet pixels. Blocks, bricks and the liquid's surface are drawn each frame."""
    def draw():
        still = P.Level(lv.theme, lv.seed, [["." if ch in "$BU~" else ch for ch in row] for row in lv.grid], [])
        img = P.render_tiles(still, (atlas.img, atlas.info))
        return img, {"w": int(img.shape[1]), "h": int(img.shape[0])}
    img, _ = _cached(("platformer", lv.theme, lv.seed, TILE, hash(tuple("".join(r) for r in lv.grid))), draw)
    out, n = [], 1024
    for y in range(0, img.shape[0], n):
        for x in range(0, img.shape[1], n):
            part = img[y:y + n, x:x + n]
            h, w = part.shape[:2]
            info = {"cell": [w, h], "anchor": [0, 0],
                    "animations": {"idle": {"row": 0, "frames": 1, "fps": 1, "loop": True}}}
            out.append((x, y, procgen.Sheet2D(part.copy(), info)))
    return out


def draw_backdrop(dl, layers, x0, y0, w, h, shift):
    """The parallax layers over a rectangle, shifted by the camera's pixels (each at its own speed)."""
    for layer in layers:
        if layer.get("tex") is None:
            layer["tex"] = procgen.image_texture(layer["image"])
        if layer["speed"] == 0:
            dl.add_image(layer["tex"].id, (x0, y0), (x0 + w, y0 + h), (0, 1), (1, 0))
            continue
        wide = BACK_W * h / BACK_H
        x = x0 - (shift * layer["speed"]) % wide
        while x < x0 + w:
            dl.add_image(layer["tex"].id, (x, y0), (x + wide, y0 + h), (0, 1), (1, 0))
            x += wide


HERO_ROWS = ("idle", "run", "jump", "fall", "climb", "crouch", "hit", "die")


class Platformer(stages.Stages):
    """A platformer game (see the module doc): frame(f) each frame, False once it stops."""

    KIND = "level"
    PAD = {"a": ("@jump", "Jump"), "b": ("@jump", ""), "x": ("@jump", ""), "y": ("@jump", ""),
           "select": ("p", "Pause"), "start": ("@menu", "Menu")}
    BACK = (0.07, 0.09, 0.1, 1)

    def settings(self):
        return platformer.settings(self.project)

    def list(self):
        return self.st["levels"]

    def setup(self):
        self.left = self.button((0.0, 0.72, 0.11, 1.0), "left")
        self.right = self.button((0.12, 0.72, 0.23, 1.0), "right")
        self.up = self.button((0.24, 0.72, 0.31, 0.86), "up")
        self.down = self.button((0.24, 0.86, 0.31, 1.0), "down")
        self.jump = self.button((0.80, 0.66, 1.0, 1.0), "jump")
        self.menu_btn = self.button((0.90, 0.0, 1.0, 0.11), "menu")
        self.run, self.cam, self.voices = None, None, {}
        self.want = (0, False, 0)
        self.watch = False                              # the planner plays (tests)

    # ------------------------------------------------------------------ making a level
    def build(self):
        spec = self.list()[self.index]
        theme, seed = spec["theme"], int(spec["seed"])
        out = {}
        yield 0.0, "Laying out the level and trying every jump"
        if self.together:                               # (a life more for each friend)
            run = platformer.Run(self.st, self.index, self.watch, self._share, self.deal["way"] == "race",
                                 len(self.party.names) - 1)
        else:
            run = platformer.Run(self.st, self.index, bot=self.watch)
            if not self.editor:
                run.ask = prizes.death
        out["run"], lv = run, run.level
        yield 0.3, "Painting the tiles"
        out["atlas"] = Atlas(theme, seed)
        yield 0.35, "Drawing the level"
        out["pieces"] = pieces(lv, out["atlas"])
        yield 0.45, "Painting the sky"
        out["layers"] = [dict(layer) for layer in P.backdrop(theme, BACK_W, BACK_H, seed)]
        yield 0.5, "Drawing the hero (only the first time)"
        hero = self.st["hero"]
        out["hero"] = procgen.Sheet2D(*_cached(("platformer-hero", hero, TILE), lambda: P.player_sheet(hero, TILE)))
        sheets, need = {}, sorted({(e["asset"], e["variant"], P.foe_sizes(e)) for e in lv.find("enemy")})
        for k, (asset, variant, size) in enumerate(need):
            yield 0.6 + 0.3 * k / max(1, len(need)), f"Drawing the {variant.replace('_', ' ')}"
            sheets[(asset, variant)] = procgen.Sheet2D(*_cached(
                ("platformer-foe", asset, variant, TILE, size),
                lambda a=asset, v=variant, s=size: P.enemy_sheet(a, v, TILE, height=s)))
        out["foe_sheets"] = sheets
        yield 0.92, "Making the sounds"
        for name in SOUNDS + (AMBIENT[theme],):
            procgen.sound(name)
        yield 1.0, "Ready"
        return out

    def begin(self, made, state):
        self.stopped()
        self.__dict__.update(made)
        lv = self.run.level
        if state is not None:
            self.run.load(state)
        self.dynamic = [(c, r) for r in range(lv.height) for c in range(lv.width) if lv.grid[r][c] in "$B~U"]
        self.sparks, self.debris, self.sprung = [], [], {}
        self.others, self.sent, self.last_home = {}, -1.0, None
        self.cam = None
        try:
            self.voices = {"amb": procgen.play(AMBIENT[lv.theme], 0.25, loop=True)}
        except Exception:  # noqa: BLE001  no sound here
            self.voices = {}

    def begun(self, spec):
        self.opening(spec, spec["name"])
        self.scripts.call("on_level", self, spec)

    def stopped(self):
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}

    @property
    def over(self):
        return self.run is not None and self.run.over is not None

    # ------------------------------------------------------------------ saved games
    def snapshot(self):
        return self.run.state() if self.run is not None and not self.run.over else None

    def fits(self, k, state):
        return state.get("key") == platformer.level_key(self.list()[k])

    def note(self):
        r = self.run
        if r is not None and not r.over:
            return f"{r.spec['name']}, {r.lives} " + ("life" if r.lives == 1 else "lives")
        return f"{len(self.stars)} of {len(self.list())} levels won"

    # ------------------------------------------------------------------ with friends
    party_turns = True
    WAYS = {"together": "Together: coins, gems and lives are shared", "race": "A race: first to the goal wins"}
    REST = 30.0                                         # seconds the rest have once the first is home

    def party_more(self, im, choice, hosting):
        ways = list(self.WAYS)
        if choice.get("way") not in ways:
            choice["way"] = "together"
        im.set_next_item_width(-90 * self.pad.scale)
        got, k = im.combo("Play", ways.index(choice["way"]), list(self.WAYS.values()))
        if got:
            choice["way"] = ways[k]

    def party_set(self, choice, who):
        return {"way": choice["way"]}

    def party_check(self, deal):
        if deal["way"] not in self.WAYS:
            raise ValueError("no such way to play")

    def _share(self, *what):
        self.party.order(what)

    def party_heard(self, who, msg):
        """Where somebody's hero is: [x, y, vx, vy, facing, animation, its time, shield]."""
        x, y, vx, vy, facing, row, k, shield = msg["at"]
        for v in (x, y, vx, vy, k):
            together.number(v, -10000, 10000)
        if self.run is None or row not in HERO_ROWS or facing not in (1, -1):
            return
        o = self.others.setdefault(who, {"x": x, "y": y})
        o.update(to=[x, y], v=[vx, vy], facing=facing, row=row, k=k, shield=bool(shield), t=0.0)

    def party_left(self, who):
        super().party_left(who)
        self.others.pop(who, None)

    def _party(self, dt):
        """The run's time, with friends: the party's clock, however fast the frames come."""
        run, p = self.run, self.party
        got = p.take()
        while got is not None:
            who, cmd = got
            try:
                run.shared(who, *cmd, mine=who == p.me)
            except together.NONSENSE:
                pass
            got = p.take()
        behind = p.time() - run.time
        if behind > 0.5:                                # (the program stood still for a while)
            run.time += behind - 0.1
            behind = 0.1
        want = (0, False, 0) if self.menu_open else self.want
        run.step(max(0.0, behind - run._acc), *want)
        if run.time - self.sent > 1 / 15 and not run.over:
            self.sent, b = run.time, run.body
            row, k = self._pose()
            p.say({"at": [round(v, 3) for v in (b.x, b.y, b.vx, b.vy)] + [1 if b.facing > 0 else -1, row,
                  round(k, 2), bool(run.shield)]}, key="at")
        for o in self.others.values():
            o["t"] += dt
            o["k"] += dt
            late = min(0.25, o["t"])
            for i, axis in enumerate("xy"):
                to = o["to"][i] + o["v"][i] * late * (1.0 if axis == "x" else 0.5)
                o[axis] += (to - o[axis]) * (1.0 if abs(to - o[axis]) > 4 else min(1.0, dt * 14))
        if run.home and not run.over:
            left = self.REST - (run.time - min(run.home.values()))
            if left <= 0 or all(w in run.home for w in p.here):
                run.finish()
            self.last_home = left

    def _on_home(self, d):
        who = d["who"]
        self.play("level_up", 0.5)
        if who == self.party.me:
            self.say("You're home!" if len(self.run.home) > 1 or len(self.party.here) < 2 else
                     "You're home first! Waiting for the rest.", 4.0)
        else:
            self.say(f"{self.party.names.get(who, 'Somebody')} is home", 3.0)

    def _on_fell(self, d):
        self.say(f"{self.party.names.get(d['who'], 'Somebody')} fell. {max(0, d['lives'])} left", 2.0)

    # ------------------------------------------------------------------ playing
    def controls(self, dt):
        k = self.keys
        if k.tap("p"):
            self.paused = not self.paused
        if self.menu_btn.pressed:
            self.menu_open = True
        move = int(self.right.held or k.down("d", "right")) - int(self.left.held or k.down("a", "left"))
        climb = int(self.down.held or k.down("s", "down")) - int(self.up.held or k.down("w", "up"))
        self.want = (move, bool(self.jump.held or k.down("space", "z", "k", "x")), climb)

    def step(self, dt):
        run = self.run
        if self.held:
            return
        if self.together:
            self._party(dt)
        else:
            run.step(dt, *self.want)
        events, run.events = run.events, []
        for what, d in events:
            getattr(self, "_on_" + what)(d)
        self.scripts.call("on_update", self, dt)
        for k in list(self.sprung):
            self.sprung[k] -= dt
            if self.sprung[k] <= 0:
                del self.sprung[k]
        for p in self.sparks + self.debris:
            p["t"] += dt
        for p in self.debris:
            p["vy"] += 40 * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
        self.sparks = [p for p in self.sparks if p["t"] < 0.6]
        self.debris = [p for p in self.debris if p["t"] < 1.2]

    def _spark(self, kind, at):
        self.sparks.append({"kind": kind, "x": at[0], "y": at[1], "t": 0.0})

    def _on_jump(self, d):
        self.play("jump", 0.4)

    def _on_spring(self, d):
        self.sprung[id(d["thing"])] = 0.25
        self.play("spring", 0.6)
        self.rumble("tap")

    def _on_bump(self, d):
        self.play("bump", 0.4)
        self.rumble("tap")

    def _on_break(self, d):
        c, r = d["at"]
        self.play("rock_break", 0.5, 1.3)
        for k in range(4):
            self.debris.append({"x": c + 0.25 + 0.5 * (k % 2), "y": r + 0.25 + 0.5 * (k // 2), "t": 0.0,
                                "vx": (-3 if k % 2 == 0 else 3) * random.uniform(0.6, 1.2),
                                "vy": -random.uniform(8, 13)})

    def _on_coin(self, d):
        self.play("coin", 0.4)
        self._spark("coin", d["at"])
        if d["mine"]:
            self.happened("item", "coin")
        self.scripts.call("on_coin", self, self.run.got["coins"])

    def _on_gem(self, d):
        self.play("gem", 0.6)
        self._spark("gem", d["at"])
        if d["mine"]:
            self.happened("item", "gem")
        self.say(f"A gem! {self.run.got['gems']} of {self.run.total['gems']}", 1.5)
        self.scripts.call("on_gem", self, self.run.got["gems"])

    def _on_item(self, d):
        if d["item"] == "shield":
            self.play("shield_block", 0.5, 1.2)
            self.say("Shield: it takes the next hit", 2.0)
        else:
            self.play("pickup", 0.6)

    def _on_blocked(self, d):
        self.play("shield_block", 0.6)
        self.rumble("block")

    def _on_hurt(self, d):
        self.play("hurt", 0.6)
        self.rumble("hurt")
        self.scripts.call("on_hurt", self, d["by"])

    def _on_stomp(self, d):
        self.play("stomp", 0.7)
        self.rumble("strike")
        self.happened("kill", d["foe"]["kind"] if isinstance(d["foe"], dict) else str(d["foe"]))
        self.scripts.call("on_stomp", self, d["foe"])

    def _on_shot(self, d):
        self.play("bow_shot", 0.35)

    def _on_splash(self, d):
        self.play("splash", 0.6)

    def _on_die(self, d):
        self.play("death_cry", 0.6, 1.2)
        self.rumble("fail")
        self.scripts.call("on_die", self, d["by"])

    def _on_back(self, d):
        if not self.run.race:
            self.say(f"{d['lives']} " + ("life" if d["lives"] == 1 else "lives") + " left", 2.0)
        self.cam = None
        self.save()

    def _on_checkpoint(self, d):
        self.play("pickup", 0.5, 0.8)
        self.say("Checkpoint", 2.0)
        self.scripts.call("on_checkpoint", self)
        self.save()

    def _on_won(self, d):
        self.play("level_up", 0.7)
        self.scripts.call("on_level_won", self, d["stars"])
        self.won(d["stars"])
        self.save()

    def _on_lost(self, d):
        self.play("fail", 0.7)
        self.scripts.call("on_lost", self)
        self.save()

    # ------------------------------------------------------------------ drawing
    def draw_world(self, f):
        sky = P.THEMES[self.run.level.theme]["sky"][1]
        scene.clear((sky[0] / 255, sky[1] / 255, sky[2] / 255, 1))

    def _camera(self, f):
        """The size of a tile in pixels, the camera moved after the hero."""
        lv, b = self.run.level, self.run.body
        ts = f.height / VIEW_ROWS
        if f.aspect < 1.0:                                  # a phone held upright: more of what's ahead
            ts = f.width / 11.0
        vw, vh = f.width / ts, f.height / ts
        tx = min(max(b.x + b.facing * 1.2 - vw * 0.46, 0.0), max(0.0, lv.width - vw))
        ty = min(max(b.y - 1.0 - vh * 0.5, 0.0), lv.height - vh) if vh < lv.height else (lv.height - vh)
        if self.cam is None:
            self.cam = [tx, ty]
        k = 0.0 if self.held else min(1.0, min(f.dt, 0.05) * 7)
        self.cam[0] += (tx - self.cam[0]) * k
        self.cam[1] += (ty - self.cam[1]) * k
        return ts

    def hud(self, f):
        self._level(f)
        self._status(f)
        self.words(f)
        if self.paused:
            size = imgui.calc_text_size("Paused")
            stages.big_text(imgui.get_background_draw_list(), (f.width / 2 - size[0], f.height * 0.42),
                            _col(1, 1, 1), "Paused", 30 * self.pad.scale)
        for btn, label in ((self.left, "<"), (self.right, ">"), (self.up, "^"), (self.down, "v"), (self.jump, "JUMP"),
                           (self.menu_btn, "II")):
            self.thumb(btn, label)

    def _level(self, f):
        run, a, dl = self.run, self.atlas, imgui.get_background_draw_list()
        lv, t = run.level, self.time
        ts = self._camera(f)
        cx, cy = self.cam
        s = ts / TILE

        def at(x, y):
            return (x - cx) * ts, (y - cy) * ts
        draw_backdrop(dl, self.layers, 0, 0, f.width, f.height, cx * ts)
        below = (lv.height - cy) * ts                       # an upright window sees under the level
        if below < f.height:
            g = P.THEMES[lv.theme]["ground"]
            dl.add_rect_filled((0, below), (f.width, f.height), _col(g[0] / 510, g[1] / 510, g[2] / 510))
        for x, y, piece in self.pieces:                      # tiles that never change
            sx, sy = at(x / TILE, y / TILE)
            if sx < f.width and sx + 1024 * s > 0:
                piece.draw(dl, "idle", sx, sy, s)
        c0, c1 = int(cx) - 1, int(cx + f.width / ts) + 2
        # those that do: blocks, bricks, the liquid's surface
        shown = {"$": a.frame("bonus", t), "B": "brick", "U": "used", "~": a.frame("liquid_top", t)}
        for c, r in self.dynamic:
            if c0 <= c <= c1 and lv.grid[r][c] in shown:
                a.draw(dl, shown[lv.grid[r][c]], *at(c, r), ts)

        def thing(name, e, dx=0.5, dy=1.0, tint=WHITE):
            if c0 - 1 <= e["x"] <= c1 + 1:
                a.draw(dl, name, *at(e["x"] - dx, e["y"] - dy), ts, tint=tint)
        for e in lv.find("decor"):
            thing(f"decor_{e['name']}", e)
        for e in lv.find("spring"):
            thing("spring_1" if id(e) in self.sprung else "spring_0", e)
        for p in lv.platforms(run.time):
            for q in range(int(p.w)):
                a.draw(dl, "platform_l" if q == 0 else "platform_r" if q == p.w - 1 else "platform_m",
                       *at(p.x + q, p.y), ts)
        for cp in run.checkpoints:
            thing("checkpoint_1" if cp["reached"] else "checkpoint_0", cp)
        thing(a.frame("goal", t), lv.find("goal")[0])
        coin, gem = a.frame("coin", t), a.frame("gem", t)
        for e in run.coins:
            thing(coin, e, dy=0.5)
        for e in run.gems:
            thing(gem, e, dy=0.5 - 0.1 * math.sin(t * 3))
        for e in run.items:
            thing(e["kind"], e, dy=0.5)
        for p in self.sparks:
            thing(coin if p["kind"] == "coin" else gem, p, dy=0.5 + p["t"] * 3,
                  tint=_col(1, 1, 1, max(0.0, 1 - p["t"] / 0.6)))
        for p in self.debris:
            a.draw(dl, "debris", *at(p["x"] - 0.5, p["y"] - 0.5), ts * 0.7)
        for foe in run.foes:
            if (foe.died or 0.0) < 1.0 and c0 - 4 <= foe.x <= c1 + 4:
                self._foe(dl, foe, at, ts, s)
        for who, o in self.others.items():
            x, y = at(o["x"], o["y"])
            if -ts < x < f.width + ts:
                tint = [0.55 + 0.45 * v for v in self.party.colour(who)]
                sheet = self.hero
                sheet.draw(dl, o["row"], x, y, s, 0 if o["facing"] > 0 else 1, sheet.frame_at(o["row"], o["k"]),
                           tint=_col(*tint))
                if o["shield"]:
                    dl.add_circle((x, y - 0.8 * ts), ts, _col(0.5, 0.75, 1, 0.5), 0, 3)
            together.name_tag(dl, (min(max(x, 40), f.width - 40), y - 2.0 * ts), self.party.names[who],
                              self.party.colour(who), 14 * self.pad.scale)
        self._hero(dl, at, ts, s)

    def _pose(self):
        """The hero's animation, and how far on it is."""
        run = self.run
        b, k = run.body, run.time
        if run.dying > 0:
            return "die", 1.2 - run.dying
        if run.hit > 0:
            return "hit", k
        if b.climbing:
            return "climb", b.y * 1.2
        if not b.on_ground:
            return ("jump", min(0.3, 0.3 - b.vy / P.PHYS["jump"] * 0.3)) if b.vy < 0 else ("fall", k)
        if abs(b.vx) > 0.6:
            return "run", k * abs(b.vx) / 5
        return "crouch" if run.held[2] > 0 else "idle", k

    def _foe(self, dl, foe, at, ts, s):
        t = self.run.time
        for shot in foe.shots:
            self.atlas.draw(dl, "shot", *at(shot["x"] - 0.5, shot["y"] - 0.5), ts, flip=shot["vx"] < 0)
        sh = self.foe_sheets[(foe.e["asset"], foe.e["variant"])]
        x, y = at(foe.x, foe.y)
        if foe.type == "flyer":                              # it hangs above its anchor
            y += sh.info.get("middle", 0.0) * s - 0.45 * ts
        column = 0 if foe.dir > 0 else 1
        if foe.died is not None:
            row = "die" if sh.has("die") else "idle"
            sh.draw(dl, row, x, y, s, column, sh.frame_at(row, foe.died), tint=_col(1, 1, 1, max(0.0, 1 - foe.died)))
            return
        row = "attack" if foe.type == "shooter" and foe.cool > 1.8 and sh.has("attack") else (
            "walk" if sh.has("walk") and foe.type != "shooter" else "idle")
        sh.draw(dl, row, x, y, s, column, sh.frame_at(row, t + foe.t))

    def _hero(self, dl, at, ts, s):
        run, sheet = self.run, self.hero
        b, (row, k) = run.body, self._pose()
        x, y = at(b.x, b.y)
        blink = run.safe > 0 and int(run.time * 12) % 2 == 0 and not run.autoplay
        sheet.draw(dl, row, x, y, s, 0 if b.facing > 0 else 1, sheet.frame_at(row, k),
                   tint=_col(1, 1, 1, 0.35) if blink else WHITE)
        if run.shield:
            dl.add_circle((x, y - b.h * ts * 0.5), b.h * ts * 0.62,
                          _col(0.5, 0.75, 1, 0.5 + 0.2 * math.sin(run.time * 6)), 0, 3)

    def _status(self, f):
        """Hearts, coins, gems and lives, and how far along the level the hero is."""
        run, a, dl = self.run, self.atlas, imgui.get_background_draw_list()
        k = max(1.0, self.pad.scale)
        icon, x, y = 26 * k, 10 * k, 10 * k
        white = _col(1, 1, 1)
        across = run.max_hearts * icon + (icon + 8) + (icon + 50 * k) + (icon + 56 * k) + 40 * k
        dl.add_rect_filled((x - 6, y - 6), (x + across, y + icon * 2 + 18 * k), _col(0, 0, 0, 0.4), 8)
        for i in range(run.max_hearts):
            a.draw(dl, "heart", x + i * icon, y, icon, tint=WHITE if i < run.hearts else _col(0.2, 0.2, 0.2, 0.6))
        x += run.max_hearts * icon + 4
        if run.shield:
            a.draw(dl, "shield", x, y, icon)
        x += icon + 8
        a.draw(dl, "coin_0", x, y, icon)
        stages.big_text(dl, (x + icon + 2, y + 2), white, str(run.got["coins"]), 20 * k)
        x += icon + 50 * k
        a.draw(dl, "gem_0", x, y, icon)
        stages.big_text(dl, (x + icon + 2, y + 2), white, f"{run.got['gems']}/{run.total['gems']}", 20 * k)
        x += icon + 56 * k
        stages.big_text(dl, (x, y + 2), white, "" if run.race else f"x{max(0, run.lives)}", 20 * k)
        limit = float(run.spec.get("time", 0) or 0)
        clock = stages.clock(limit - run.time if limit else run.time, 1)
        stages.big_text(dl, (10 * k, y + icon + 4), white, f"{run.spec['name']}   {clock}   {run.score:,}", 16 * k)
        lv = run.level
        way = max(1.0, abs(lv.goal[0] - lv.start[0]))
        frac = min(1.0, max(0.0, abs(run.body.x - lv.start[0]) / way))
        bx, by, wide = 10 * k, y + icon + 28 * k, across - 16 * k
        dl.add_rect_filled((bx, by), (bx + wide, by + 6 * k), _col(0, 0, 0, 0.4), 3)
        dl.add_rect_filled((bx, by), (bx + wide * frac, by + 6 * k), _col(1, 0.85, 0.3, 0.9), 3)
        for cp in run.checkpoints:
            cf = min(1.0, abs(cp["x"] - lv.start[0]) / way)
            dl.add_circle_filled((bx + wide * cf, by + 3 * k), 4 * k,
                                 _col(0.3, 0.9, 0.4) if cp["reached"] else _col(0.7, 0.7, 0.7))
        self._top = y + icon * 2 + 20 * k

    def ending(self, f):
        run = self.run
        won = run.over == "won"
        self.centred(f, ("Level clear!" if won else "Game over") + "###end", 360)
        if run.home:                                        # with friends: who came home when
            for n, (who, t) in enumerate(sorted(run.home.items(), key=lambda q: q[1]), 1):
                imgui.text_colored((*self.party.colour(who), 1.0), f"{n}. {self.party.name(who)}  {stages.clock(t, 1)}")
            for who in self.party.here:
                if who not in run.home:
                    imgui.text_colored((*self.party.colour(who), 1.0), f"-  {self.party.name(who)}")
        if won and not run.race:
            stages.star_row(run.stars())
        elif run.spec.get("time") and run.time >= float(run.spec["time"]):
            imgui.text("Out of time.")
        imgui.text(f"Coins {run.got['coins']} of {run.total['coins']}, gems {run.got['gems']} of {run.total['gems']}")
        imgui.text(f"Foes stomped {run.got['foes']}, time {stages.clock(run.time, 1)}, score {run.score:,}")
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a platformer project in a window of its own."""
    stages.play(Platformer, project, title)
