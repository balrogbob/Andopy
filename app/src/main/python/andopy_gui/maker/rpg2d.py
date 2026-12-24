"""The game maker's 2D RPG mode: a role-playing game in the old style, top-down or isometric, on
andopy_gui.jrpg2d (procibattle.jrpg makes the world, procibattle.battle runs the turn-based fights).

game.json, mode "rpg2d", keeps the game in "rpg2d" (its levels are not used):

    view          "topdown" or "iso"
    world         {"seed", "style" (a terrain style), "towns", "dungeons", "floors", "size"}: the world
                  procibattle.jrpg.world makes: an overworld, towns with an inn, shops, a smith and a
                  chapel, villagers with quests, and dungeons floor by floor down to a boss
    party         hero classes (knight, guard, archer, mage, rogue, cleric, barbarian), up to four
    level, gold   the party's level and gold at the start
    items         {item: count} in the bag at the start (health_potion, mana_potion, elixir...)
    encounters    how often monsters jump out, times the world's own rate (0: never)
    intro         the first line on screen
    goal          "bosses" (beat every dungeon's boss), "flag" (goal_flag set: by a fight, a person
                  or a script) or "none"; won_text is said when it's won
    places        things placed by hand on the world's maps: [{"id", "kind", "map" (a map id:
                  overworld, town0, dungeon2_1...), "cell": [x, y], "name", "props"}], kinds:
        person    {"variant" (a character), "role", "lines" (said in turn), "sells" (item variants),
                  "wander" (tiles), "flag" (set when talked to), "gives": {"gold", "items"} (once)}
        chest     {"gold", "items"}
        sign      {"text"}
        fight     {"foes" (creature variants, e.g. wolf, orc, skeleton), "level", "flag" (set when won)}

Scripts (the project's Python files) get hooks: on_start(game), on_map(game, map), on_update(game, dt),
on_talk(game, person), on_use(game, thing), on_battle(game, result, foes) and on_won(game). game is the
jrpg2d.Game: game.say(text), game.flags (kept all game), game.gold, game.bag, game.party, game.map,
game.start_battle(foes(...)), game.win_game(text); foes(variant, ..., level=) makes monsters.
"""

import copy
import importlib
import json
import math

from andopy_gui.maker.project import (CLASSES_2D as CLASSES, DEFAULTS_2D as DEFAULTS, GOALS_2D as GOALS,
                                     PLACE_KINDS as KINDS, PLACE_PROPS, VIEWS_2D as VIEWS, new_place,
                                     rpg2d_settings, validate_rpg2d as validate)



class _Later:
    """A module imported when first used: the world and the places need no GL, the game and editor do."""

    def __init__(self, name):
        self._name, self._mod = name, None

    def __getattr__(self, key):
        if self._mod is None:
            self._mod = importlib.import_module(self._name)
        return getattr(self._mod, key)


imgui, jrpg2d = _Later("andopy_gui.imgui"), _Later("andopy_gui.jrpg2d")

__all__ = ["CLASSES", "DEFAULTS", "GOALS", "KINDS", "PLACE_PROPS", "VIEWS", "Designer", "Play", "apply_places",
           "build_world", "foes", "new_place", "play", "settings", "validate"]

VIEW_NAMES = ["Top-down", "Isometric"]
STYLES = ("temperate", "highlands", "river", "islands", "desert", "arctic")
GOAL_NAMES = ["Beat every dungeon's boss", "A flag is set (a fight, a person, a script)", "None: wander"]
PEOPLE = ("peasant", "merchant", "blacksmith", "miner", "farmer", "herder", "apothecary", "healer", "guard",
          "knight", "mage", "archer", "rogue", "cleric", "barbarian")
FOES = ("giant_rat", "slime", "crow", "wolf", "spider", "bat", "boar", "goblin_archer", "orc", "skeleton",
        "zombie", "bear", "dire_wolf", "troll", "ogre", "orc_brute", "drake")
MARK = {"person": (0.35, 0.8, 1.0), "chest": (1.0, 0.8, 0.25), "sign": (0.85, 0.85, 0.7), "fight": (1.0, 0.3, 0.25)}

NEW_SCRIPT = '''"""This 2D RPG's own rules. The hooks below are called by the game (game is andopy_gui.jrpg2d.Game)."""
from andopy_gui.maker.rpg2d import foes


def on_start(game):
    game.flags.setdefault("talked", 0)


def on_talk(game, person):
    game.flags["talked"] += 1


def on_battle(game, result, beaten):
    if result == "won" and game.flags.get("talked", 0) >= 3 and not game.flags.get("thanked"):
        game.flags["thanked"] = True
        game.say("Word of your deeds spreads.")
'''


def settings(project):
    """The project's "rpg2d" dict, with anything missing filled in (in place)."""
    return rpg2d_settings(project.data)


def world_key(st):
    return json.dumps(st["world"], sort_keys=True)


def base_world(st):
    from procibattle import jrpg
    w = st["world"]
    return jrpg.world(int(w["seed"]), towns=int(w["towns"]), dungeons=int(w["dungeons"]), floors=int(w["floors"]),
                      size=int(w["size"]), style=w["style"])


def foes(*variants, level=1, seed=0):
    """rpg.enemy dicts for creature variants at a level (for game.start_battle in a script)."""
    from procibattle import rpg
    return [rpg.enemy(v, int(level), seed=seed + i) for i, v in enumerate(variants)]


def _tree(lines, sells):
    """A talk tree that says lines in turn, then offers the wares (if any) and goodbye."""
    lines = [str(t) for t in lines] or ["..."]
    tree = {}
    for i, text in enumerate(lines):
        last = i == len(lines) - 1
        opts = [] if last else [{"text": "Go on.", "next": f"l{i + 1}"}]
        if last and sells:
            opts.append({"text": "Show me your wares.", "next": "start", "action": "open_shop"})
        opts.append({"text": "Farewell.", "next": "bye"})
        tree["start" if i == 0 else f"l{i}"] = {"text": text, "options": opts}
    tree["bye"] = {"text": "Safe roads.", "options": []}
    return tree


def _free_cell(m, x, y):
    """The nearest tile to (x, y) a person can stand on (no wall, door or other person)."""
    best, bd = None, 1e9
    for yy in range(max(0, y - 6), min(m.height, y + 7)):
        for xx in range(max(0, x - 6), min(m.width, x + 7)):
            if m.walkable(xx, yy) and not m.exit_at(xx, yy):
                d = abs(xx - x) + abs(yy - y)
                if d < bd:
                    best, bd = (xx, yy), d
    return best


def place_look(p):
    """How a place is drawn: {"model", "cell"} for a person or fight, an object dict for a chest or sign."""
    x, y = p["cell"]
    pr, seed = p["props"], sum(map(ord, p["id"]))
    if p["kind"] == "person":
        return {"cell": [x, y], "model": {"asset": "characters/fantasy", "variant": pr.get("variant") or "peasant",
                                          "params": {"style": "chibi"}, "seed": seed}}
    if p["kind"] == "fight":
        e = foes((pr.get("foes") or ["wolf"])[0], level=int(pr.get("level", 1)), seed=seed)[0]
        return {"cell": [x, y], "model": {"asset": e["asset"], "variant": e["variant"], "params": {}, "seed": seed}}
    if p["kind"] == "chest":
        return {"kind": "chest", "asset": "dungeon/prop", "variant": "chest", "pos": [x + 0.5, y + 0.5]}
    return {"kind": "prop", "asset": "medieval/prop", "variant": "signpost", "pos": [x + 0.5, y + 0.5]}


def apply_places(world, st):
    """Puts the hand-placed people, chests, signs and fights onto the world's maps (in place)."""
    from procibattle import rpg
    for p in st["places"]:
        m = world.maps.get(p.get("map"))
        if m is None:
            continue
        x = max(0, min(m.width - 1, int(p["cell"][0])))
        y = max(0, min(m.height - 1, int(p["cell"][1])))
        pr, kind = p["props"], p["kind"]
        if kind in ("chest", "sign"):
            extra = {"place": p["id"], "name": p["name"]}
            if kind == "chest":
                extra.update(gold=int(pr.get("gold", 0)), items=list(pr.get("items", [])), opened=False)
                m.add_object("chest", "dungeon/prop", "chest", (x + 0.5, y + 0.5), (x, y, 1, 1), **extra)
            else:
                m.add_object("prop", "medieval/prop", "signpost", (x + 0.5, y + 0.5), (x, y, 1, 1),
                             text=str(pr.get("text", "")), **extra)
            continue
        c = _free_cell(m, x, y)
        if c is None:
            continue
        n = {"id": p["id"], "name": p["name"], "cell": list(c), "home": list(c), "facing": "s", "quest": None,
             "place": p["id"], "flag": pr.get("flag") or "", "shop": None, "lines": {"greeting": []}}
        if kind == "person":
            sells = [rpg.item(v) for v in pr.get("sells", []) if v]
            n.update(role=pr.get("role") or "villager", wander=int(pr.get("wander", 0)), shop=sells or None,
                     tree=_tree(pr.get("lines", []), sells), gives=copy.deepcopy(pr.get("gives") or {}),
                     lines={"greeting": list(pr.get("lines", []))[:1]},
                     model={"asset": "characters/fantasy", "variant": pr.get("variant") or "peasant",
                            "params": {"style": "chibi"}, "seed": sum(map(ord, p["id"]))})
        else:
            group = foes(*(pr.get("foes") or ["wolf"]), level=int(pr.get("level", 1)), seed=sum(map(ord, p["id"])))
            n.update(role="foe", wander=0, foes=group, foe=group[0],
                     model={"asset": group[0]["asset"], "variant": group[0]["variant"], "params": {},
                            "seed": sum(map(ord, p["id"]))})
        m.npcs.append(n)


def build_world(st):
    """The world for a game: procibattle's, with the places on it and the encounter rate applied."""
    w = base_world(st)
    k = max(0.0, float(st.get("encounters", 1.0)))
    for m in w.maps.values():
        for z in m.zones.values():
            z["rate"] = min(0.5, z["rate"] * k)
    apply_places(w, st)
    return w


# --------------------------------------------------------------------------- playing

class Play:
    """A project's 2D RPG in a view (the editor's Play), or a window: frame(f) is False once it stops."""

    def __init__(self, project, view, ui, editor=False, start=None):
        from andopy_gui.maker import runtime, saving
        self.project = project
        st = self.st = settings(project)
        self.scripts = runtime.Scripts(project)
        self.prepared = {}
        self.game = jrpg2d.Game(project.title, view=st["view"], seed=int(st["world"]["seed"]), party=st["party"],
                                intro=st["intro"], gold=int(st["gold"]), level=int(st["level"]),
                                items=st["items"], goal="bosses" if st["goal"] == "bosses" else "none",
                                world=lambda: build_world(st), window=view, ui=ui, hooks=self._hook,
                                save=None if editor else saving.slot_for(project),
                                awards=saving.awards_for(project, editor),
                                editor=editor, start=start, **{k: st["world"][k] for k in
                                                               ("towns", "dungeons", "floors", "size", "style")})
        self.game.foes = foes
        self.game.keeps = (lambda: saving.script_state(self.scripts, self.game),
                           lambda state: saving.scripts_loaded(self.scripts, self.game, state))

    @property
    def running(self):
        return self.game.running

    def _hook(self, event, *args):
        g = self.game
        if event == "talk":
            n = args[0]
            if n.get("flag"):
                g.flags[n["flag"]] = True
            gives = n.get("gives") or {}
            if (gives.get("gold") or gives.get("items")) and not n.get("given"):
                from procibattle import rpg
                n["given"] = True
                g.gold += int(gives.get("gold") or 0)
                for v in gives.get("items") or []:
                    g.take(rpg.item(v))
                g.say(f"{n['name']} gives you " + ", ".join(
                    ([f"{gives['gold']} gold"] if gives.get("gold") else []) +
                    [v.replace("_", " ") for v in gives.get("items") or []]))
        self.scripts.call("on_" + event, g, *args)
        if event == "update" and self.st["goal"] == "flag" and self.st["goal_flag"] \
                and g.flags.get(self.st["goal_flag"]) and g.mode == "map":
            g.win_game(self.st.get("won_text") or None)

    def frame(self, f):
        return self.game.frame(f)

    def finish(self):
        self.game.stop()


def play(project, title=None):
    """Plays a 2D RPG project in a window of its own."""
    from andopy_gui import gl
    view = gl.window(title or project.title)
    ui = imgui.Renderer(view)
    game = Play(project, view, ui)
    try:
        gl.run(view, game.frame)
    finally:
        game.game.save()


# --------------------------------------------------------------------------- the editor

def _combo(label, value, options, names=None):
    options = list(options)
    shown = list(names) if names is not None else [str(o) for o in options]
    if value not in options:
        options.insert(0, value)
        shown.insert(0, str(value))
    changed, i = imgui.combo(label, options.index(value), shown)
    return changed, options[i]


def _words(text):
    return [w.strip() for w in text.split(",") if w.strip()]


def _item_counts(text):
    out = {}
    for bit in text.split(","):
        name, _, n = bit.partition(":")
        if name.strip():
            try:
                out[name.strip()] = max(1, int(n.strip() or 1))
            except ValueError:
                out[name.strip()] = 1
    return out


class Designer:
    """The editor's 2D RPG side: the Game, World and Places tabs, and the map on the right where places
    are tapped, added and dragged about."""

    def __init__(self, editor):
        self.ed = editor
        self.st = settings(editor.project)
        self.world, self.key = None, None
        self.map_id = "overworld"
        self.sel = None                  # the selected place's id
        self.adding = None               # a kind to add at the next tap
        self.art, self.art_view = None, None
        self.zoom, self.centre = 1.0, None
        self.fingers, self.pinch, self.drag = {}, None, None

    # ---- the world
    def ensure_world(self):
        if self.world is None or self.key != world_key(self.st):
            self.world, self.key = base_world(self.st), world_key(self.st)
            if self.map_id not in self.world.maps:
                self.map_id = self.world.start_map
            self.centre = None
        if self.art is None or self.art_view != self.st["view"]:
            self.art, self.art_view = jrpg2d.Art(self.st["view"], jrpg2d.TILE[self.st["view"]]), self.st["view"]
            self.centre = None
        return self.world

    @property
    def map(self):
        return self.ensure_world().maps[self.map_id]

    @property
    def tile(self):
        return jrpg2d.TILE[self.st["view"]]

    def place(self, pid=None):
        pid = pid or self.sel
        return next((p for p in self.st["places"] if p["id"] == pid), None)

    def here(self):
        return [p for p in self.st["places"] if p["map"] == self.map_id]

    # ---- the screen
    def area(self, f):
        x0 = self.ed.panel_w
        return x0, 0.0, f.width - x0, f.height

    def fit(self, f):
        m = self.map
        rows = m.height if self.st["view"] == "iso" else 0
        from procibattle import jrpg
        a = jrpg.screen(self.st["view"], 0, 0, self.tile, rows)
        b = jrpg.screen(self.st["view"], m.width, m.height, self.tile, rows)
        c = jrpg.screen(self.st["view"], m.width, 0, self.tile, rows)
        d = jrpg.screen(self.st["view"], 0, m.height, self.tile, rows)
        xs, ys = [p[0] for p in (a, b, c, d)], [p[1] for p in (a, b, c, d)]
        _, _, w, h = self.area(f)
        self.centre = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        self.zoom = max(0.1, min(3.0, 0.95 * min(w / (max(xs) - min(xs)), h / (max(ys) - min(ys)))))

    def to_screen(self, f, x, y):
        from procibattle import jrpg
        rows = self.map.height if self.st["view"] == "iso" else 0
        px, py = jrpg.screen(self.st["view"], x, y, self.tile, rows)
        x0, y0, w, h = self.area(f)
        return x0 + w / 2 + (px - self.centre[0]) * self.zoom, y0 + h / 2 + (py - self.centre[1]) * self.zoom

    def to_tile(self, f, sx, sy):
        from procibattle import jrpg
        rows = self.map.height if self.st["view"] == "iso" else 0
        x0, y0, w, h = self.area(f)
        px = self.centre[0] + (sx - x0 - w / 2) / self.zoom
        py = self.centre[1] + (sy - y0 - h / 2) / self.zoom
        return jrpg.to_tile(self.st["view"], px, py, self.tile, rows)

    def pick(self, f, sx, sy):
        tx, ty = self.to_tile(f, sx, sy)
        best, bd = None, 0.9
        for p in self.here():
            d = math.hypot(p["cell"][0] + 0.5 - tx, p["cell"][1] + 0.5 - ty)
            if d < bd:
                best, bd = p["id"], d
        return best

    # ---- touches (from the editor's view region)
    def down(self, f):
        self.fingers[f.id] = f
        if len(self.fingers) == 2:
            a, b = list(self.fingers.values())
            self.pinch = (math.hypot(a.x - b.x, a.y - b.y) or 1.0, (a.x + b.x) / 2, (a.y + b.y) / 2)
            self.drag = None
        elif len(self.fingers) == 1 and self.sel is not None and self.ed.frame_ is not None \
                and self.pick(self.ed.frame_, f.x, f.y) == self.sel:
            self.drag = f.id

    def move(self, f):
        fr = self.ed.frame_
        if fr is None or self.centre is None:
            return
        if len(self.fingers) >= 2 and self.pinch:
            a, b = list(self.fingers.values())[:2]
            dist = math.hypot(a.x - b.x, a.y - b.y) or 1.0
            mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
            self.zoom = max(0.1, min(4.0, self.zoom * dist / self.pinch[0]))
            self.centre = (self.centre[0] - (mx - self.pinch[1]) / self.zoom,
                           self.centre[1] - (my - self.pinch[2]) / self.zoom)
            self.pinch = (dist, mx, my)
        elif self.drag == f.id and self.place() is not None:
            tx, ty = self.to_tile(fr, f.x, f.y)
            m = self.map
            self.place()["cell"] = [max(0, min(m.width - 1, int(tx))), max(0, min(m.height - 1, int(ty)))]
        elif len(self.fingers) == 1:
            self.centre = (self.centre[0] - (f.x - f._px) / self.zoom, self.centre[1] - (f.y - f._py) / self.zoom)

    def up(self, f):
        self.fingers.pop(f.id, None)
        if len(self.fingers) < 2:
            self.pinch = None
        if self.drag == f.id:
            self.drag = None
            return
        fr = self.ed.frame_
        if fr is None or f.cancelled or math.hypot(f.dx, f.dy) >= 12 * self.ed.pad.scale or f.duration >= 0.6:
            return
        self.tap(fr, f.x, f.y)

    def tap(self, f, sx, sy):
        """A tap on the map: adds the armed kind there, or picks the place under it."""
        tx, ty = self.to_tile(f, sx, sy)
        m = self.map
        if self.adding and m.inside(int(tx), int(ty)):
            p = new_place(self.st, self.adding, self.map_id, (int(tx), int(ty)))
            self.sel, self.adding = p["id"], None
            self.ed.tab = "Places"
            return
        self.sel = self.pick(f, sx, sy)
        if self.sel is not None:
            self.ed.tab = "Places"

    def wheel(self, amount):
        self.zoom = max(0.1, min(4.0, self.zoom * (1.15 ** amount)))

    # ---- drawing the map
    def draw(self, f):
        m = self.map
        if self.centre is None:
            self.fit(f)
        art, s = self.art, self.zoom
        dl = imgui.get_background_draw_list()
        from procibattle import jrpg
        view = self.st["view"]
        rows = m.height if view == "iso" else 0
        ox, oy = self.to_screen(f, *jrpg.to_tile(view, 0, 0, self.tile, rows))
        ground = art.ground(m)
        if ground:
            for x, y, piece in ground:
                piece.draw(dl, "idle", ox + x * s, oy + y * s, s)
        items = sorted(m.drawables(view), key=lambda t: t[0])
        for p in self.here():          # the places, drawn as the game will draw them
            x, y = p["cell"]
            items.append((jrpg.depth(view, x + 0.5, y + 0.5), "place", p))
        items.sort(key=lambda t: t[0])
        for _, what, d in items:
            if what == "place":
                d = place_look(d)
            if "model" in d:
                sx, sy = self.to_screen(f, d["cell"][0] + 0.5, d["cell"][1] + 0.5)
                sh = art.walker(d["model"])
                if sh:
                    sh.draw(dl, "idle", sx, sy, s, jrpg2d.FACES.index(d.get("facing", "s")))
            else:
                sx, sy = self.to_screen(f, *d["pos"])
                sh = art.object(d)
                if sh:
                    sh.draw(dl, "idle", sx, sy, s)
        fg = imgui.get_foreground_draw_list()
        for e in m.exits:
            if e.get("to") is None and e["kind"] != "door":
                continue
            sx, sy = self.to_screen(f, e["cell"][0] + 0.5, e["cell"][1] + 0.5)
            label = e.get("role") or (self.world.maps[e["to"]].name if e.get("to") in self.world.maps else e["kind"])
            fg.add_circle_filled((sx, sy), 4, jrpg2d.col(0.3, 1.0, 0.5, 0.9))
            fg.add_text((sx + 6, sy - 7), jrpg2d.col(0.8, 1.0, 0.85, 0.9), str(label))
        sx, sy = self.to_screen(f, m.start[0] + 0.5, m.start[1] + 0.5)
        fg.add_circle((sx, sy), 9, jrpg2d.col(0.3, 1.0, 0.4), 0, 2)
        for p in self.here():
            sx, sy = self.to_screen(f, p["cell"][0] + 0.5, p["cell"][1] + 0.5)
            r, g, b = MARK[p["kind"]]
            sel = p["id"] == self.sel
            fg.add_circle_filled((sx, sy), 7 if sel else 5, jrpg2d.col(r, g, b, 0.95))
            if sel:
                fg.add_circle((sx, sy), 12, jrpg2d.col(1, 1, 1), 0, 2)
            fg.add_text((sx + 8, sy - 8), jrpg2d.col(r, g, b), p["name"])
        if art.busy:
            done, total = art.progress
            fg.add_text((self.ed.panel_w + 10, f.height - 24), jrpg2d.col(1, 1, 1, 0.8),
                        f"drawing the map {done}/{total}")

    def overlay(self, f):
        """The map picker and Fit, at the top right of the view."""
        imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
        imgui.set_next_window_bg_alpha(0.6)
        imgui.begin("##rpgmap", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        w = self.ensure_world()
        ids = list(w.maps)
        imgui.set_next_item_width(220 * self.ed.pad.scale)
        changed, mid = _combo("##map", self.map_id, ids, [w.maps[i].name for i in ids])
        if changed:
            self.show(mid)
        imgui.same_line()
        if imgui.button("Fit"):
            self.fit(f)
        if self.adding:
            imgui.text_colored((1, 0.9, 0.4, 1), f"Tap the map to place a {self.adding}")
        imgui.end()

    def show(self, map_id):
        self.map_id, self.centre, self.sel = map_id, None, None

    # ---- the panel's tabs
    def game_fields(self):
        st = self.st
        imgui.separator_text("2D role-playing game")
        _, st["view"] = _combo("View", st["view"], VIEWS, VIEW_NAMES)
        imgui.text("Party")
        party = st["party"]
        for i, c in enumerate(list(party)):
            imgui.push_id(f"hero{i}")
            _, party[i] = _combo(f"Hero {i + 1}", c, CLASSES)
            if len(party) > 1:
                imgui.same_line()
                if imgui.small_button("x"):
                    party.pop(i)
            imgui.pop_id()
        if len(party) < 4 and imgui.button("Add a hero"):
            party.append(next(c for c in CLASSES if c not in party))
        _, st["level"] = imgui.slider_int("Level", int(st["level"]), 1, 20)
        _, st["gold"] = imgui.input_int("Gold", int(st["gold"]))
        changed, text = imgui.input_text("Bag", ", ".join(f"{k}: {v}" for k, v in st["items"].items()))
        if changed:
            st["items"] = _item_counts(text)
        _, st["intro"] = imgui.input_text("First words", st["intro"])
        _, st["goal"] = _combo("Goal", st["goal"], GOALS, GOAL_NAMES)
        if st["goal"] == "flag":
            _, st["goal_flag"] = imgui.input_text("Flag", st["goal_flag"])
        _, st["won_text"] = imgui.input_text("When won", st["won_text"])

    def world_tab(self):
        st, w = self.st, self.st["world"]
        _, w["seed"] = imgui.input_int("Seed", int(w["seed"]))
        imgui.same_line()
        if imgui.small_button("New"):
            w["seed"] = int(w["seed"]) * 7919 % 100003 + 1
        _, w["style"] = _combo("Land", w["style"], STYLES)
        _, w["towns"] = imgui.slider_int("Towns", int(w["towns"]), 1, 4)
        _, w["dungeons"] = imgui.slider_int("Dungeons", int(w["dungeons"]), 0, 4)
        _, w["floors"] = imgui.slider_int("Floors each", int(w["floors"]), 1, 5)
        _, w["size"] = imgui.slider_int("Size (tiles)", int(w["size"]), 40, 96)
        _, st["encounters"] = imgui.slider_float("Monsters", float(st["encounters"]), 0.0, 3.0, "x%.1f")
        imgui.separator_text("Maps")
        world = self.ensure_world()
        for mid, m in world.maps.items():
            n = sum(1 for p in st["places"] if p["map"] == mid)
            if imgui.selectable(f"{m.name} ({m.kind}{', ' + str(n) + ' placed' if n else ''})##{mid}",
                                mid == self.map_id):
                self.show(mid)
        imgui.text_disabled("Changing the world can move what's placed on it.")

    def places_tab(self):
        st = self.st
        m = self.map
        imgui.text(f"On {m.name}:")
        for kind in KINDS:
            if imgui.button(f"+ {kind}"):
                self.adding = kind
            imgui.same_line()
        imgui.new_line()
        for p in self.here():
            if imgui.selectable(f"{p['name']} ({p['kind']}) at {p['cell'][0]}, {p['cell'][1]}##{p['id']}",
                                p["id"] == self.sel):
                self.sel = p["id"]
        p = self.place()
        if p is None or p["map"] != self.map_id:
            imgui.text_disabled("Tap a place on the map, or add one and tap where it goes.")
            others = len(st["places"]) - len(self.here())
            if others:
                imgui.text_disabled(f"{others} more on other maps (World tab).")
            return
        imgui.separator_text(p["kind"].capitalize())
        pr = p["props"]
        _, p["name"] = imgui.input_text("Name", p["name"])
        if p["kind"] == "person":
            _, pr["variant"] = _combo("Looks like", pr["variant"], PEOPLE)
            _, pr["role"] = imgui.input_text("Role", pr["role"])
            changed, text = imgui.input_text_multiline("Says (a line each)", "\n".join(pr["lines"]),
                                                       (-1, 80 * self.ed.pad.scale))
            if changed:
                pr["lines"] = [t for t in text.split("\n") if t.strip()]
            changed, text = imgui.input_text("Sells", ", ".join(pr["sells"]))
            if changed:
                pr["sells"] = _words(text)
            _, pr["wander"] = imgui.slider_int("Wanders", int(pr["wander"]), 0, 6)
            _, pr["flag"] = imgui.input_text("Sets flag", pr["flag"])
            g = pr.setdefault("gives", {"gold": 0, "items": []})
            _, g["gold"] = imgui.input_int("Gives gold", int(g.get("gold", 0)))
            changed, text = imgui.input_text("Gives items", ", ".join(g.get("items", [])))
            if changed:
                g["items"] = _words(text)
        elif p["kind"] == "chest":
            _, pr["gold"] = imgui.input_int("Gold", int(pr["gold"]))
            changed, text = imgui.input_text("Items", ", ".join(pr["items"]))
            if changed:
                pr["items"] = _words(text)
        elif p["kind"] == "sign":
            _, pr["text"] = imgui.input_text_multiline("Text", pr["text"], (-1, 60 * self.ed.pad.scale))
        else:
            changed, text = imgui.input_text("Foes", ", ".join(pr["foes"]))
            if changed:
                pr["foes"] = _words(text)[:6]
            imgui.text_disabled("e.g. " + ", ".join(FOES[:8]))
            _, pr["level"] = imgui.slider_int("Level", int(pr["level"]), 1, 20)
            _, pr["flag"] = imgui.input_text("Sets flag when won", pr["flag"])
        imgui.text_disabled(f"At {p['cell'][0]}, {p['cell'][1]}: drag it on the map to move it.")
        if imgui.button("Delete"):
            st["places"].remove(p)
            self.sel = None

    def start_here(self, f):
        """(map id, x, y) for Play here: the walkable tile nearest the middle of the view."""
        m = self.map
        if self.centre is None:
            return None
        x0, y0, w, h = self.area(f)
        tx, ty = self.to_tile(f, x0 + w / 2, y0 + h / 2)
        c = _free_cell(m, int(tx), int(ty)) or tuple(m.start)
        return self.map_id, c[0], c[1]

