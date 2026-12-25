"""Work in a maker game: mining, farming, animal husbandry, herb gathering and crafting at stations, with
skills that level up, a pack of resources and tools, and traders who buy and sell them (procibattle.work).

The kinds (entity "kind" in game.json; classes here, subclassed by scripts like the others):

    rock      a rock or ore vein (props source: a procibattle.work SOURCES rock, e.g. "copper_vein"): USE
              mines it with a pickaxe, stroke by stroke; it cracks, breaks into its ore and comes back later
    herb      an herb patch (props source, e.g. "redleaf_patch"): USE picks it; it grows back
    plot      a tilled field of cells x rows (props crop: what it's sown with, "" for any seed you carry):
              USE sows a seed (with a hoe), waters it (with a watering can; rain waters it too), and
              harvests it when ripe. Crops grow only while the soil is wet and wilt if it stays dry
    animal    a farm animal (props animal, e.g. "dappled_cow"; wander: how far it roams): USE feeds it,
              and once it's had time, milks, shears or collects from it
    station   a crafting station (props station, e.g. "smelter"): USE lists its recipes; making one is a
              timed job that takes the inputs from your pack and puts the outputs in
    npc       with props trade set to a profession (miner, blacksmith, farmer, rancher, apothecary, healer):
              USE opens their trade: buy their wares, sell them what they deal in

The player has skills (game.player.skills, a work.Skills), a pack (game.player.pack, a work.Inventory) and
at most one job at a time (game.player.job): walking away stops it. I (or the Pack button) shows the pack.

game.json "work" (project.py): {"capacity": stacks the pack holds, "tools": tools to start with,
"items": {resource: count} to start with, "speed": how fast crops grow, animals get ready and rocks come
back (2.0: twice as fast)}. A level's "resources" {"rocks": n, "herbs": n, "level": skill level} scatters
rocks and herbs over it when it starts; goal "work" ends the level once its "work_goal" is met:
{"gold": n, "have": {resource: n}, "skills": {skill: level}, "text": what the HUD says}.

Scripts can call give(game, name, n), take(game, name, n), xp(game, skill, amount) and start_job(...).
"""

import math
import random

import numpy as np

from andopy_gui import imgui, procgen
from andopy_gui.maker import entities as _entities
from andopy_gui.maker.entities import Behaviour, _np
from procibattle import work as W

DEFAULTS = {"capacity": 24, "tools": [], "items": {}, "speed": 1.0}
WATER_TIME = 90.0        # seconds a watered plot stays wet
STROKE = 0.8             # seconds a stroke takes (mining, milking...)
RAIN = ("drizzle", "rain", "storm")
WORKER_CLIPS = ["idle", "walk", "run", "attack", "hit", "die", "work"] + sorted({a[0] for a in W.ACTIVITIES.values()})


def settings(project):
    s = dict(DEFAULTS)
    s.update(project.data.get("work") or {})
    return s


def speed(game):
    return max(0.01, float(settings(game.project).get("speed", 1.0) or 1.0))


def label(name):
    return W.label(name)


# ------------------------------------------------------------------ the player's skills and pack
def setup(game):
    """Gives the player skills, a pack and the project's starting tools and items (once, at the start)."""
    s = settings(game.project)
    p = game.player
    p.skills = W.Skills()
    p.pack = W.Inventory(int(s.get("capacity", 24)))
    for t in s.get("tools") or []:
        if t in W.TOOLS or t in W.RESOURCES:
            p.pack.add(t, 1)
    for k, n in (s.get("items") or {}).items():
        if k in W.TOOLS or k in W.RESOURCES:
            p.pack.add(k, int(n))
    p.job = None
    game.work_menu = None     # {"station": entity} or {"trader": entity, "shop": ...} while a window is open
    game.pack_open = False


def ready(game):
    if not hasattr(game.player, "pack"):
        setup(game)


def give(game, name, n=1):
    """Puts n of a resource or tool in the pack; returns how many fitted (the rest are lost)."""
    ready(game)
    got = game.player.pack.add(name, n)
    if got < n:
        game.say("Your pack is full.")
    return got


def take(game, name, n=1):
    ready(game)
    return game.player.pack.take(name, n)


def has(game, name, n=1):
    ready(game)
    return game.player.pack.count(name) >= n


def xp(game, skill, amount):
    """Adds xp to a skill; says so (and plays a fanfare) when it levels up."""
    if not skill:
        return None
    ready(game)
    up = game.player.skills.add(skill, amount)
    if up is not None:
        game.say(f"{W.label(skill)} is now level {up}!")
        game.play("skill_up", 0.8)
    return up


def skill(game, name):
    ready(game)
    return game.player.skills.level(name) if name else 99


def gained(game, got, verb="You get"):
    """Puts what work gave ({resource: n}) in the pack and says so."""
    bits = []
    for k, n in got.items():
        n = give(game, k, n)
        if n:
            bits.append(f"{n} {W.label(k).lower()}")
    if bits:
        game.say(f"{verb} " + ", ".join(bits) + ".")
        game.play("pickup", 0.5)
    return bits


# ------------------------------------------------------------------ jobs: work done stroke by stroke
def start_job(game, target, act, strokes=1, every=STROKE, stroke=None, done=None, what=""):
    """Starts work on target: `strokes` strokes `every` seconds apart, each playing act's sound (act: a
    work.activity() dict) and calling stroke(k, strokes); then done(). Walking off stops it."""
    ready(game)
    p = game.player
    if p.job is not None and p.job["target"] is target:
        return p.job
    p.job = {"target": target, "clip": act.get("clip") or "work", "sound": act.get("sound"),
             "done_sound": act.get("done"), "every": float(every), "strokes": max(1, int(strokes)), "k": 0,
             "t": 0.0, "time": 0.0, "stroke": stroke, "done": done, "what": what, "at": p.pos.copy()}
    target_pos = getattr(target, "pos", None)
    if target_pos is not None:
        dx, dz = float(target_pos[0] - p.pos[0]), float(target_pos[2] - p.pos[2])
        if dx or dz:
            p.yaw = math.degrees(math.atan2(dx, dz))
    return p.job


def stop_job(game, why=None):
    p = game.player
    if getattr(p, "job", None) is not None:
        p.job = None
        if why:
            game.say(why)


def _step_job(game, dt):
    p = game.player
    job = p.job
    if job is None:
        return
    t = job["target"]
    moved = float(np.linalg.norm((p.pos - job["at"])[[0, 2]]))
    if moved > 0.35 or game.talking is not None or not getattr(t, "alive", True):
        stop_job(game)
        return
    job["t"] += dt
    job["time"] += dt
    if job["t"] < job["every"]:
        return
    job["t"] = 0.0
    job["k"] += 1
    if job["sound"]:
        game.play(job["sound"], 0.7, random.uniform(0.93, 1.07), at=getattr(t, "pos", None))
    if getattr(game.mode, "hands", None) is not None:     # first person: the hands swing with it
        game.mode.attacked()
    if job["stroke"] is not None:
        with game.company.acting(t):
            game._safe(job["stroke"], job["k"], job["strokes"])
    if job["k"] >= job["strokes"]:
        p.job = None
        if job["done_sound"]:
            game.play(job["done_sound"], 0.8, at=getattr(t, "pos", None))
        if job["done"] is not None:
            with game.company.acting(t):
                game._safe(job["done"])


def worker_rig(game, spec):
    """The player's character as a Rig that has the work clips too (mine, hoe, milk...)."""
    cache = game.__dict__.setdefault("_worker_rigs", {})
    k = game.models.key(spec)
    if k not in cache:
        m = game.models.model(spec)
        if "hold" in m.meta:
            from procibattle import figure
            want = [c for c in WORKER_CLIPS if c in figure.CLIPS]
            cache[k] = procgen.Rig(m, team="blue", clips=procgen.clips(m, want))
        else:
            cache[k] = game.models.get(spec, "blue", True)
    return cache[k]


def job_clip(game):
    """(clip, time) of the player's job, or None."""
    job = getattr(game.player, "job", None)
    if job is None:
        return None
    return job["clip"], job["time"]


# ------------------------------------------------------------------ each step
def tick(game, dt):
    ready(game)
    _step_job(game, dt)
    if game.talking is None and game.keys.tap("i"):
        game.pack_open = not game.pack_open
    menu = game.work_menu
    if menu is not None:
        who = menu.get("station") or menu.get("trader")
        if who is None or not who.alive or game.player.distance(who) > who.reach + 1.5:
            game.work_menu = None


def raining(game):
    w = game.spec["environment"].get("weather", "none")
    return w in RAIN and game.level is not None and game.level.outdoor


def scatter(game):
    """Rocks and herbs over the level, from its "resources" ({"rocks", "herbs", "level"}), away from the
    start and from each other: added to game.entities (the runtime starts them with the rest)."""
    res = game.spec.get("resources") or {}
    rocks, herbs = int(res.get("rocks", 0) or 0), int(res.get("herbs", 0) or 0)
    if not rocks and not herbs:
        return []
    lv = game.level
    top = int(res.get("level", 1) or 1)
    rng = random.Random(f"{game.spec['generator'].get('seed', 0)}:{game.index}:resources")
    start = lv.start[0]
    taken = [e.pos for e in game.entities] + [start]
    reach = float(res.get("spread", 28.0))
    out = []
    want = [("rock", rocks), ("herb", herbs)]
    for kind, n in want:
        pool = [s for s, d in W.SOURCES.items() if d["kind"] == kind and d["level"] <= top]
        if kind == "rock":    # the commoner rocks more often
            pool = [s for s in pool for _ in range(max(1, 4 - W.SOURCES[s]["level"] // 4))]
        for k in range(n):
            for _ in range(40):
                a, r = rng.uniform(0, math.tau), rng.uniform(4.0, reach)
                p = _np((start[0] + math.sin(a) * r, start[1] + 2.0, start[2] + math.cos(a) * r))
                q = lv.floor(p, radius=3.0)
                if q is None or not lv.can_stand(q) or abs(float(q[1]) - float(start[1])) > 6.0:
                    continue
                if any(math.hypot(float(q[0] - t[0]), float(q[2] - t[2])) < 2.2 for t in taken):
                    continue
                src = rng.choice(pool)
                from andopy_gui.maker import project as proj
                spec = proj.new_entity(kind, [float(v) for v in q], name=W.label(src),
                                       model={"asset": W.world_asset(src)[0], "variant": src,
                                              "seed": rng.randrange(1000)},
                                       yaw=rng.uniform(0, 360), entity_id=f"res_{kind}{k}", source=src)
                ent = KINDS[kind](game, spec, q)
                game.entities.append(ent)
                taken.append(q)
                out.append(ent)
                break
    return out


# ------------------------------------------------------------------ the work goal
def goal_lines(game):
    """[(text, done)] of the level's work goal."""
    g = game.spec.get("work_goal") or {}
    p = game.player
    ready(game)
    out = []
    if g.get("gold"):
        out.append((f"Earn {int(g['gold'])} gold ({min(p.gold, int(g['gold']))})", p.gold >= int(g["gold"])))
    for k, n in (g.get("have") or {}).items():
        have = p.pack.count(k)
        out.append((f"Have {n} {W.label(k).lower()} ({min(have, int(n))})", have >= int(n)))
    for k, n in (g.get("skills") or {}).items():
        out.append((f"{W.label(k)} level {n}", p.skills.level(k) >= int(n)))
    works = getattr(game, "works", None)
    made = works.factory.made if works is not None else {}
    for k, n in (g.get("made") or {}).items():
        have = made.get(k, 0)
        out.append((f"Machines make {n} {W.label(k).lower()} ({min(have, int(n))})", have >= int(n)))
    return out


def goal_met(game):
    lines = goal_lines(game)
    return bool(lines) and all(done for _, done in lines)


# ------------------------------------------------------------------ the HUD: pack, station, trade, job
def hud_status(game):
    """Lines in the status window: the job's progress and the work goal."""
    p = game.player
    job = getattr(p, "job", None)
    if job is not None:
        frac = (job["k"] + job["t"] / job["every"]) / job["strokes"]
        imgui.push_style_color(imgui.Col_.plot_histogram, (0.85, 0.7, 0.3, 1))
        imgui.progress_bar(min(1.0, frac), (220, 0), job["what"] or job["clip"])
        imgui.pop_style_color()
    if game.spec.get("goal") == "work":
        g = game.spec.get("work_goal") or {}
        if g.get("text"):
            imgui.text_wrapped(g["text"])
        for text, done in goal_lines(game):
            imgui.text(("[x] " if done else "[ ] ") + text)
    if active(game) and imgui.button(f"Pack {p.pack.stacks()}/{p.pack.capacity} (I)"):
        game.pack_open = not game.pack_open


def active(game):
    """Whether this game has work in it (the Pack button shows)."""
    p = game.player
    return game.project.mode != "commander" and (bool(getattr(p, "pack", None) and p.pack.items) or any(
        e.kind in KINDS or e.kind == "machine" or e.props.get("trade") for e in game.entities))


def hud(game, f):
    ready(game)
    if game.pack_open:
        _pack_window(game, f)
    menu = game.work_menu
    if menu is not None and "station" in menu:
        _station_window(game, f, menu["station"])
    elif menu is not None and "trader" in menu:
        _trade_window(game, f, menu)


def _window(game, f, title, x=0.5, width=420):
    imgui.set_next_window_pos((f.width * x, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((min(width, f.width * 0.92), 0))
    imgui.set_next_window_bg_alpha(0.9)
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)


def _colour(name):
    c = W.RESOURCES[name]["colour"] if name in W.RESOURCES else W.SKILLS[W.TOOLS[name][0]][1] \
        if name in W.TOOLS else (200, 200, 200)
    return (c[0] / 255, c[1] / 255, c[2] / 255, 1.0)


def _pack_window(game, f):
    p = game.player
    _window(game, f, "Pack##work", 0.25 if game.work_menu else 0.5, 360)
    imgui.text("Skills")
    for name, (lab, col, _) in W.SKILLS.items():
        lv = p.skills.level(name)
        imgui.push_style_color(imgui.Col_.plot_histogram, (col[0] / 255, col[1] / 255, col[2] / 255, 1))
        imgui.progress_bar(p.skills.progress(name), (-1, 0), f"{lab} {lv}")
        imgui.pop_style_color()
    imgui.separator()
    tools = [k for k in p.pack.items if k in W.TOOLS]
    stuff = [k for k in p.pack.items if k not in W.TOOLS]
    imgui.text("Tools: " + (", ".join(W.label(t) for t in tools) if tools else "none"))
    imgui.text(f"Carrying ({p.pack.stacks()}/{p.pack.capacity} stacks, worth {p.pack.worth()} gold):")
    if not stuff:
        imgui.text("  nothing yet")
    for k in sorted(stuff, key=lambda n: (W.RESOURCES[n]["kind"], n)):
        imgui.text_colored(_colour(k), f"  {W.label(k)}")
        imgui.same_line()
        imgui.text(f"x{p.pack.count(k)}")
    if imgui.button("Close##pack", (-1, 0)):
        game.pack_open = False
    imgui.end()


def _needs_text(game, r):
    bits = []
    if r["skill"] and skill(game, r["skill"]) < r["level"]:
        bits.append(f"{W.label(r['skill'])} {r['level']}")
    if r["tool"] and not has(game, r["tool"]):
        bits.append(W.label(r["tool"]).lower())
    for k, n in r["inputs"].items():
        if not has(game, k, n):
            bits.append(f"{n - game.player.pack.count(k)} more {W.label(k).lower()}")
    return "needs " + ", ".join(bits) if bits else ""


def _station_window(game, f, st):
    _window(game, f, f"{st.name}##station", 0.72 if game.pack_open else 0.5, 440)
    names = st.recipes()
    if not names:
        imgui.text_wrapped(W.STATIONS[st.station][3].capitalize() + ".")
    for k, n in enumerate(names):
        r = W.recipe(n)
        ins = ", ".join(f"{v} {W.label(i).lower()}" for i, v in r["inputs"].items())
        outs = ", ".join(f"{v} {W.label(o).lower()}" for o, v in r["outputs"].items())
        imgui.text_wrapped(f"{ins}  ->  {outs}")
        why = _needs_text(game, r)
        if why:
            imgui.text_colored((0.9, 0.55, 0.45, 1), "  " + why)
        elif imgui.button(f"Make ({r['time']:.0f} s)##r{k}", (-1, 0)):
            game.work_menu = None
            st.make(n)
        imgui.separator()
    if imgui.button("Close##station", (-1, 0)):
        game.work_menu = None
    imgui.end()


def _trade_window(game, f, menu):
    p, who, shop = game.player, menu["trader"], menu["shop"]
    _window(game, f, f"{who.name}##trade", 0.72 if game.pack_open else 0.5, 460)
    imgui.text(f"Your gold: {p.gold}")
    imgui.separator()
    imgui.text("Buy:")
    for k, (item, price) in enumerate(shop["sells"].items()):
        imgui.text_colored(_colour(item), f"  {W.label(item)}")
        imgui.same_line()
        imgui.text(f"{price} gold")
        imgui.same_line()
        if p.gold >= price and p.pack.room_for(item) > 0:
            if imgui.small_button(f"Buy##b{k}"):
                buy(game, shop, item)
        else:
            imgui.text_disabled("(can't)")
    imgui.separator()
    imgui.text("Sell:")
    goods = sellable(game, shop)
    if not goods:
        imgui.text("  nothing they deal in")
    for k, (item, price) in enumerate(goods.items()):
        imgui.text_colored(_colour(item), f"  {W.label(item)} x{p.pack.count(item)}")
        imgui.same_line()
        imgui.text(f"{price} each")
        imgui.same_line()
        if imgui.small_button(f"Sell##s{k}"):
            sell(game, shop, item, 1)
        imgui.same_line()
        if imgui.small_button(f"All##a{k}"):
            sell(game, shop, item, p.pack.count(item))
    imgui.separator()
    if imgui.button("Done##trade", (-1, 0)):
        game.work_menu = None
    imgui.end()


# ------------------------------------------------------------------ trading
def open_trade(game, who, profession):
    """Opens who's trade window (profession: a key of work.SHOPS)."""
    ready(game)
    if profession not in W.SHOPS:
        game.say(f"{who.name} has nothing to trade.")
        return None
    game.work_menu = {"trader": who, "shop": W.shop(profession)}
    return game.work_menu


def sellable(game, shop):
    """{item: price each} of what the pack holds that the shop buys."""
    out = {}
    for item, n in game.player.pack.items.items():
        d = W.RESOURCES.get(item)
        if n > 0 and d is not None and d["kind"] in shop["buys"]:
            out[item] = max(1, int(round(d["value"] * shop["buys"][d["kind"]])))
    return out


def buy(game, shop, item, n=1):
    price = shop["sells"].get(item)
    p = game.player
    if price is None or p.gold < price * n:
        game.say("You can't afford that.")
        return 0
    got = give(game, item, n)
    p.gold -= price * got
    if got:
        game.play("coin", 0.7)
        game.say(f"Bought {got} {W.label(item).lower()} for {price * got} gold.")
    return got


def sell(game, shop, item, n=1):
    price = sellable(game, shop).get(item)
    if price is None:
        return 0
    got = take(game, item, n)
    game.player.gold += price * got
    if got:
        game.play("coin", 0.8, 1.1)
        game.say(f"Sold {got} {W.label(item).lower()} for {price * got} gold.")
    return got


# ------------------------------------------------------------------ the kinds
def _with_params(spec, **params):
    if not spec:
        return spec
    out = dict(spec)
    out["params"] = dict(spec.get("params") or {}, **params)
    return out


class Rock(Behaviour):
    """A rock or ore vein (props source): mined with USE, stroke by stroke, with the tool its source needs."""
    kind = "rock"
    solid = True
    reach = 2.2

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.source = self.props.get("source") or (self.model or {}).get("variant") or "boulder"
        if self.source not in W.SOURCES:
            self.source = "boulder"
        self.info = W.SOURCES[self.source]
        self.stage = "whole"
        self.down_t = 0.0
        self.radius = 0.7 * self.scale
        if not self.name or self.name == self.kind.capitalize():
            self.name = W.label(self.source)

    def regrow(self):
        r = self.props.get("regrow")
        return float(r if r not in (None, "", 0) else self.info["regrow"]) / speed(self.game)

    def blocked(self):
        """Why the player can't work it now ("" if they can)."""
        s = self.info
        if s["tool"] and not has(self.game, s["tool"]):
            return f"You need a {W.label(s['tool']).lower()}."
        if skill(self.game, s["skill"]) < s["level"]:
            return f"You need {W.label(s['skill'])} level {s['level']}."
        return ""

    def use(self, by):
        if self.stage == "rubble":
            self.say("Nothing left here for now.", every=2.0)
            return
        why = self.blocked()
        if why:
            self.say(why, every=1.5)
            return
        n = W.hits(self.source, self.game.player.skills)
        start_job(self.game, self, W.activity(self.source), n, STROKE, self._stroke, self._done,
                  f"{W.label(self.info['skill'])}: {self.name}")

    def _stroke(self, k, n):
        top = self.pos + _np((0, 0.4 * self.scale, 0))
        self.game.effect("dust" if self.info["kind"] == "rock" else "debris", top, 0.8)
        if self.info["kind"] == "rock" and k * 2 >= n and k < n:
            self.stage = "cracked"

    def _done(self):
        g, sk = self.game, self.info["skill"]
        before = g.player.skills.level(sk)
        got = W.gather(self.source, g.player.skills, random.Random(hash((self.id, g.time))), self.info["tool"])
        gained(g, got, "You mine" if self.info["kind"] == "rock" else "You pick")
        after = g.player.skills.level(sk)
        if after > before:
            g.say(f"{W.label(sk)} is now level {after}!")
            g.play("skill_up", 0.8)
        if self.info["kind"] == "rock":
            g.effect("debris", self.pos + _np((0, 0.3, 0)), 1.2)
        self.stage = "rubble"
        self.solid = False
        self.down_t = self.regrow()

    def update(self, dt):
        if self.stage == "rubble":
            self.down_t -= dt
            if self.down_t <= 0 and self.game.player.distance(self) > 1.2:
                self.stage = "whole"
                self.solid = True

    @property
    def look(self):
        return _with_params(self.model, stage=self.stage)

    def draw(self, r):
        if not self.visible or not self.model:
            return
        thing = self.game.models.get(self.look, self.team, False)
        thing.draw(r, self.matrix(), (1.0, 0.45, 0.45, 1.0) if self.flash > 0 else self.tint)


class Herb(Rock):
    """An herb patch (props source): picked with USE (some need an herb knife); grows back."""
    kind = "herb"
    solid = False
    reach = 1.8

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        if self.info["kind"] != "herb":
            self.source, self.info = "redleaf_patch", W.SOURCES["redleaf_patch"]
        self.solid = False

    def _done(self):
        super()._done()
        self.solid = False

    def update(self, dt):
        super().update(dt)
        self.solid = False

    @property
    def look(self):
        return _with_params(self.model, picked=self.stage == "rubble")


class Plot(Behaviour):
    """A tilled field (props crop, "" for any seed you carry): sow, water, harvest with USE."""
    kind = "plot"
    reach = 2.6

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.wet_t = float(self.props.get("wet", 0.0) or 0.0)
        self.cells = []
        self.local = []

    def start(self):
        meta = self.game.models.model(self.model).meta if self.model else {"cells": [[0, 0.14, 0]]}
        self.local = [tuple(c) for c in meta.get("cells", [[0, 0.14, 0]])]
        fp = meta.get("footprint", [2.0, 2.0])
        self.reach = 0.5 * max(fp) * self.scale + 1.4
        self.radius = 0.5 * max(fp) * self.scale
        planted = self.props.get("planted") or ""
        self.cells = [{"crop": planted or None, "grown": 0.0, "dry": 0.0} for _ in self.local]
        if planted and planted not in W.CROPS:
            for c in self.cells:
                c["crop"] = None

    def cell_pos(self, k):
        x, y, z = self.local[k]
        return (self.matrix() @ np.array([x, y, z, 1.0], dtype=np.float32))[:3]

    def stage(self, c):
        if c["crop"] is None:
            return None
        if c["dry"] >= W.CROP_WILT:
            return "wilted"
        return W.crop_stage(c["crop"], c["grown"])

    @property
    def wet(self):
        return self.wet_t > 0 or raining(self.game)

    def update(self, dt):
        self.wet_t = max(0.0, self.wet_t - dt)
        wet = self.wet
        grow = dt * speed(self.game)
        for c in self.cells:
            if c["crop"] is None or self.stage(c) == "wilted":
                continue
            if wet:
                c["dry"] = 0.0
                if self.stage(c) != "ripe":
                    c["grown"] += grow
            elif self.stage(c) != "ripe":
                c["dry"] += grow

    def _nearest(self, which):
        p = self.game.player.pos
        best, bd = None, None
        for k, c in enumerate(self.cells):
            if which(c):
                q = self.cell_pos(k)
                d = math.hypot(float(q[0] - p[0]), float(q[2] - p[2]))
                if bd is None or d < bd:
                    best, bd = k, d
        return best

    def seed(self):
        """The crop to sow next: props crop, else the first seed in the pack the player has the skill for."""
        g = self.game
        want = self.props.get("crop") or ""
        names = [want] if want in W.CROPS else list(W.CROPS)
        for n in names:
            c = W.crop(n)
            if has(g, c["seed"]) and skill(g, "farming") >= c["level"]:
                return n
        return None

    def use(self, by):
        g = self.game
        k = self._nearest(lambda c: self.stage(c) == "ripe")
        if k is not None:
            start_job(g, self, W.activity("harvest"), 1, 0.7, done=lambda: self._harvest(k), what="Harvesting")
            return
        k = self._nearest(lambda c: self.stage(c) == "wilted")
        if k is not None:
            start_job(g, self, W.activity("dig"), 1, 0.7, done=lambda: self._clear(k), what="Clearing")
            return
        growing = [c for c in self.cells if c["crop"] is not None]
        if growing and not self.wet:
            if has(g, "watering_can"):
                start_job(g, self, W.activity("water"), 2, 0.7, done=self._water, what="Watering")
            else:
                self.say("The soil is dry. You need a watering can.", every=2.0)
            return
        k = self._nearest(lambda c: c["crop"] is None)
        if k is not None:
            if not has(g, "hoe"):
                self.say("You need a hoe to sow here.", every=2.0)
                return
            crop = self.seed()
            if crop is None:
                want = self.props.get("crop")
                self.say(f"You have no {W.label(W.crop(want)['seed']).lower()}." if want in W.CROPS
                         else "You have no seeds you can sow.", every=2.0)
                return
            start_job(g, self, W.activity("plant"), 2, 0.6, done=lambda: self._plant(k, crop), what="Sowing")
            return
        c = growing[0] if growing else None
        if c is not None:
            info = W.crop(c["crop"])
            left = max(0.0, info["grow"] * info["stages"] - c["grown"]) / speed(g)
            self.say(f"The {c['crop']} is {self.stage(c)}: ripe in about {left:.0f} s.", every=1.0)

    def _plant(self, k, crop):
        if take(self.game, W.crop(crop)["seed"]):
            self.cells[k].update(crop=crop, grown=0.0, dry=0.0)
            xp(self.game, "farming", 2)
            self.say(f"You sow {crop}." + ("" if self.wet else " Water it to make it grow."))

    def _water(self):
        self.wet_t = WATER_TIME
        self.game.effect("splash", self.pos + _np((0, 0.2, 0)), 1.2)
        self.say("The soil is wet.")

    def _clear(self, k):
        self.cells[k].update(crop=None, grown=0.0, dry=0.0)
        self.say("You clear the withered crop.")

    def _harvest(self, k):
        g = self.game
        c = self.cells[k]
        info = W.crop(c["crop"])
        rng = random.Random(hash((self.id, k, g.time)))
        got = {c["crop"]: rng.randint(*info["yield"])}
        back = rng.randint(*info["seeds"])
        if back:
            got[info["seed"]] = back
        gained(g, got, "You harvest")
        xp(g, "farming", info["xp"])
        if info["regrows"]:
            c["grown"] = info["grow"] * (info["stages"] - 1)
        else:
            c.update(crop=None, grown=0.0, dry=0.0)

    def draw(self, r):
        if not self.visible or not self.model:
            return
        g = self.game
        g.models.get(_with_params(self.model, wet=self.wet), self.team, False).draw(r, self.matrix(), self.tint)
        for k, c in enumerate(self.cells):
            st = self.stage(c)
            if st is None:
                continue
            m = {"asset": "work/crop", "variant": c["crop"], "seed": k % 3, "params": {"stage": st}}
            x, y, z = (float(v) for v in self.cell_pos(k))
            g.models.get(m, self.team, False).draw(r, procgen.yaw_matrix(x, y, z, self.yaw + k * 47, self.scale))


class Animal(Behaviour):
    """A farm animal (props animal): roams near home and grazes; USE feeds it, then milks, shears or
    collects from it once it's ready."""
    kind = "animal"
    solid = True
    animated = True
    reach = 2.4

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.animal = self.props.get("animal") or (self.model or {}).get("variant") or "dappled_cow"
        if self.animal not in W.ANIMALS:
            self.animal = "dappled_cow"
        self.info = W.animal(self.animal)
        self.home = self.pos.copy()
        self.ready = bool(self.props.get("ready", True))
        self.fed = self.ready
        self.ready_t = 0.0
        self.shorn = False
        self.goal, self.wait = None, random.uniform(1.0, 4.0)
        self.call_t = random.uniform(6.0, 20.0)
        self.radius = 0.9 * self.scale
        if not self.name or self.name == self.kind.capitalize():
            self.name = self.info["label"]

    @property
    def look(self):
        return _with_params(self.model, shorn=self.shorn, young=bool(self.props.get("young", False)))

    def call(self):
        c = W.ANIMAL_CALLS.get(self.animal)
        name, pitch = (c, 1.0) if isinstance(c, str) else c
        self.game.play(name, 0.7, pitch * random.uniform(0.92, 1.08), at=self.pos)

    def update(self, dt):
        g = self.game
        if self.fed and not self.ready:
            self.ready_t -= dt * speed(g)
            if self.ready_t <= 0:
                self.ready, self.shorn = True, False
        self.call_t -= dt
        if self.call_t <= 0:
            self.call_t = random.uniform(12.0, 30.0)
            if g.player.distance(self) < 18:
                self.call()
        if self.puppet:              # with friends: the host's device walks it about
            return
        job = getattr(g.player, "job", None)
        if job is not None and job["target"] is self:
            self.clip, self.goal = "idle", None
            return
        if self.goal is not None:
            self.clip = "walk"
            if self.walk_toward(self.goal, 0.9, dt) or getattr(self, "stuck", False):
                self.goal, self.wait = None, random.uniform(2.0, 6.0)
            return
        self.wait -= dt
        if self.wait <= 0:
            roam = float(self.props.get("wander", 4.0) or 0.0)
            pick = random.random()
            if pick < 0.45 and roam > 0:
                a, d = random.uniform(0, math.tau), random.uniform(0.5, roam)
                q = g.level.floor(self.home + _np((math.sin(a) * d, 1.0, math.cos(a) * d)), radius=2.0)
                if q is not None:
                    self.goal = q
            self.clip = "eat" if pick > 0.7 else "idle"
            self.t = 0.0
            self.wait = random.uniform(3.0, 7.0)

    def use(self, by):
        g, info = self.game, self.info
        if skill(g, "husbandry") < info["level"]:
            self.say(f"You need Husbandry level {info['level']} to work with it.", every=2.0)
            return
        self.face(by)
        if self.ready:
            if info["tool"] and not has(g, info["tool"]):
                self.say(f"It's ready. You need a {W.label(info['tool']).lower()}.", every=2.0)
                return
            what = {"milk_pail": "Milking", "shears": "Shearing"}.get(info["tool"], "Collecting")
            start_job(g, self, W.activity(self.animal), 3, STROKE, done=self._produce,
                      what=f"{what}: {self.name}")
        elif not self.fed:
            if not has(g, info["feed"]):
                self.say(f"It's hungry. It eats {W.label(info['feed']).lower()}.", every=2.0)
                return
            start_job(g, self, W.activity("feed"), 1, 0.7, done=self._feed, what=f"Feeding: {self.name}")
        else:
            self.say(f"Not ready yet: about {max(1, int(self.ready_t / speed(g)))} s.", every=1.0)

    def _feed(self):
        if take(self.game, self.info["feed"]):
            self.fed, self.ready_t = True, self.info["every"]
            self.clip, self.t = "eat", 0.0
            self.call()
            self.say(f"{self.name} eats.")

    def _produce(self):
        g, info = self.game, self.info
        rng = random.Random(hash((self.id, g.time)))
        got = {k: rng.randint(lo, hi) for k, (lo, hi) in info["produce"].items()}
        gained(g, {k: n for k, n in got.items() if n > 0}, "You get")
        xp(g, "husbandry", info["xp"])
        self.ready, self.fed = False, False
        self.shorn = info["tool"] == "shears"
        self.call()

    def draw(self, r):
        if not self.visible or not self.model:
            return
        thing = self.game.models.get(self.look, self.team, True)
        thing.draw(r, self.matrix(), clip=self.clip, time=self.t, tint=self.tint)


class Station(Behaviour):
    """A crafting station (props station): USE lists what it makes; making is a timed job."""
    kind = "station"
    solid = True
    animated = True
    reach = 2.4

    def __init__(self, game, spec, pos):
        super().__init__(game, spec, pos)
        self.station = self.props.get("station") or (self.model or {}).get("variant") or "workbench"
        if self.station not in W.STATIONS:
            self.station = "workbench"
        self.busy = False
        self.radius = 0.9 * self.scale
        if not self.name or self.name == self.kind.capitalize():
            self.name = W.label(self.station)

    def recipes(self):
        only = self.props.get("recipes") or []
        names = W.recipes(station=self.station)
        return [n for n in names if n in only] if only else names

    def use(self, by):
        g = self.game
        if self.station == "healer_cot":
            self._treat()
            return
        ready(g)
        g.work_menu = {"station": self}

    def make(self, name):
        """Starts making a recipe here (a job): False if the player can't."""
        g = self.game
        r = W.recipe(name)
        if not g.player.pack.can_craft(name, g.player.skills):
            self.say(_needs_text(g, r).capitalize() + ".", every=1.0)
            return False
        self.busy = True
        strokes = max(1, int(round(r["time"])))
        out = ", ".join(W.label(o).lower() for o in r["outputs"])
        start_job(g, self, W.activity(name), strokes, 1.0, done=lambda: self._made(name), what=f"Making {out}")
        return True

    def _made(self, name):
        g = self.game
        self.busy = False
        r = W.recipe(name)
        lv = g.player.skills.level(r["skill"]) if r["skill"] else None
        if not g.player.pack.craft(name, g.player.skills):
            self.say("You no longer have what it needs.")
            return
        bits = ", ".join(f"{n} {W.label(o).lower()}" for o, n in r["outputs"].items())
        self.say(f"You make {bits}.")
        if r["skill"] and g.player.skills.level(r["skill"]) > lv:
            g.say(f"{W.label(r['skill'])} is now level {g.player.skills.level(r['skill'])}!")
            g.play("skill_up", 0.8)
        g.effect("sparks" if r["skill"] == "smithing" else "dust", self.pos + _np((0, 1.0, 0)), 0.8)

    def _treat(self):
        g = self.game
        p = g.player
        if p.health >= p.max_health:
            self.say("You're well. The healer's cot is for the hurt.", every=2.0)
            return
        if not has(g, "bandage"):
            self.say("Rest here with a bandage to heal.", every=2.0)
            return

        def done():
            if take(g, "bandage"):
                g._give(heal=35 + 3 * skill(g, "healing"))
                xp(g, "healing", 8)
                self.say("You bind your wounds and rest.")
        start_job(g, self, W.activity("treat"), 3, 1.0, done=done, what="Resting")

    def update(self, dt):
        job = getattr(self.game.player, "job", None)
        self.busy = job is not None and job["target"] is self
        self.clip = "work" if self.busy else "idle"

    def draw(self, r):
        if not self.visible or not self.model:
            return
        lit = self.props.get("lit")
        spec = _with_params(self.model, lit=bool(lit if lit is not None else W.STATIONS[self.station][2]))
        thing = self.game.models.get(spec, self.team, True)
        thing.draw(r, self.matrix(), clip=self.clip, time=self.t, tint=self.tint)


KINDS = {"rock": Rock, "herb": Herb, "plot": Plot, "animal": Animal, "station": Station}
_entities.KINDS.update(KINDS)
