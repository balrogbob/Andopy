"""Skarnfall: a real-time strategy game in two dimensions. Three peoples want one world: the Compact, who dig and build;
the Skarn, who were under it; and the Lattice, who were there before either. Nine missions, three for each, battles
against the computer on fields made fresh, and battles with up to three friends, on the same side or not.

Gather ore and gas, build a base, make an army, and see to it that yours is the last one standing. The rules are
procibattle's warfront module and the missions its warstory; the pictures are its models, seen from sixteen sides.

Mouse and keys: left click or drag chooses, right click orders. The card's buttons are the keys Q to T, A to G and Z to
B, just as they lie. Shift: one order after another. Control and 1 to 9 make a group, the number chooses it. F1 idle
hands, F2 the army, H home, Space the last alarm, arrows or the middle button move the field, the wheel zooms, P pauses.
Touch: tap to choose and tap to order, drag to move the field, pinch to zoom, rest a finger and drag for a box.
A gamepad: the left stick is the pointer and the right moves the field, A chooses, X orders, Y the army, B back.

The screen is andopy_gui.maker.war_view and the match (with friends too) andopy_gui.maker.war_match, which the Game
Maker's strategy games share.
"""
import random

from andopy_gui import awards, controls, friends, gl, imgui, saves
from andopy_gui.maker import war_match
from procibattle import warfield, warfront, warstory
from procibattle.warfront import FACTIONS
from procibattle.warmind import LEVELS

BADGES = awards.Awards("skarnfall", [
    awards.Award("first", "Boots Down", "Win a battle", icon="boots"),
    awards.Award("compact", "Paid in Full", "Finish the Compact's three missions", icon="shield"),
    awards.Award("skarn", "The Brood Is Fed", "Finish the Skarn's three missions", icon="meat"),
    awards.Award("lattice", "Show Your Working", "Finish the Lattice's three missions", icon="gem"),
    awards.Award("hard", "No Easy Ground", "Win a mission on hard", icon="trophy"),
    awards.Award("brutal", "Unreasonable", "Beat a brutal opponent", icon="danger"),
    awards.Award("quick", "Before Lunch", "Win against the computer within eight minutes", icon="time"),
    awards.Award("clean", "Nobody Left Behind", "Win against the computer and lose fewer than ten", icon="health"),
    awards.Award("killed", "Outnumbered", "Beat five hundred units in all", icon="axe", goal=500),
    awards.Award("ore", "Deep Pockets", "Gather a hundred thousand ore in all", icon="gold", goal=100000),
    awards.Award("peoples", "All Three Sides", "Win against the computer with each people", icon="refresh", goal=3),
    awards.Award("big", "The Big One", "Have a paragon, a leviathan or a monolith of your own", icon="up"),
    awards.Award("together", "Better Company", "Win a battle with friends", icon="party")
])
ABOUT = {
    "compact": "Tough, patient and well armed. They build by hand, mend what's broken and hold their ground.",
    "skarn": "Fast, cheap and many. Everything they have is grown, heals by itself and runs on the mat.",
    "lattice": "Few, dear and strong. Shields come back, and what they make comes out at any beacon."
}
THEMES = {"any": "Any", **war_match.THEMES}

view = gl.window("Skarnfall")
ui = imgui.Renderer(view)
ctl = controls.Controls(view, lock=False)


class Game(war_match.Match):

    def __init__(self):
        super().__init__(view, ctl, "Skarnfall", ("skarnfall/1", "Skarnfall"), BADGES)
        self.slot = saves.Slot("skarnfall")
        self.auto = saves.Auto(45.0)
        d = (self.slot.read() if self.slot.exists() else None) or {}
        self.kept = dict(done={}, battle=None, options={}, set=dict(people="compact", theme="any", size="middling",
                                                                    rivals=1, level="easy", teams="each"))
        for k in self.kept:
            self.kept[k] = d.get(k, self.kept[k])
        o = self.kept["options"]
        self.voice_mode, self.music_on, self.volume = o.get("voices", "speak"), o.get("music",
                                                                                      True), o.get("volume", 1.0)
        self.page, self.sorry = "title", ""
        self.playing = None  # what this battle is: {"mission", "level"} or {"plan"}
        self.pick = "boots"
        self.level = "normal"
        self.field_seed, self.shown = random.randrange(1, 10**6), None
        self.show = None  # the loader of the battle behind the title
        self.behind_title()

    # -- the battle behind the title

    def behind_title(self):
        n = random.randrange(1, 1000)
        a, b = random.sample(sorted(FACTIONS), 2)
        w = warfront.World(warfield.generate(n, 2, 64), [dict(people=a, ai="hard"), dict(people=b, ai="hard")], seed=n)

        def lay_out():
            for i in range(90):
                for _ in range(20):
                    w.step()
                w.pop_events()
                yield 0.1 * i / 90, "Somewhere on Skarnfall"
            yield from self.scene.lay_out(w, 0, (0.1, 1.0))

        self.watch, self.quiet = None, True
        self.w, self.me = w, 0
        self.show = war_match.procgen.Loader(lay_out(), "Skarnfall")

    # -- what's kept

    def save(self):
        n = sum(1 for v in self.kept["done"].values() if v)
        self.slot.write(self.kept, f"{n} of {len(warstory.MISSIONS)} missions")

    def keep(self):
        """Keeps the battle that's going on, to go on with later."""
        if self.w is not None and self.playing and not self.friends and self.state == "play" and not self.w.over:
            self.kept["battle"] = dict(world=self.w.to_dict(), playing=self.playing, title=self.title, me=self.me)
            self.save()

    def chose(self):
        self.kept["options"] = dict(voices=self.voice_mode, music=self.music_on, volume=round(self.volume, 2))
        self.save()

    # -- beginning a battle

    def mission(self, id):
        self.playing = dict(mission=id, level=self.level)
        self.fight(warstory.build(id, self.level), warstory.BY_ID[id]["title"])

    def fight(self, world, title, me=0, resumed=False):
        self.quiet = False
        order = [m["id"] for m in warstory.MISSIONS]
        more = [("again", "Again", False)]
        if self.playing.get("mission") in order[:-1]:
            more.insert(0, ("next", "The next mission", True))
        self.begin(world, me, title, resumed, more)

    def plan(self):
        """What the skirmish page has chosen, as war_match.skirmish() wants it."""
        s = self.kept["set"]
        rng = random.Random(self.field_seed)
        sides = [dict(people=s["people"], team=0, name="You")]
        names = {}
        for k in range(s["rivals"]):
            people = rng.choice(sorted(FACTIONS))
            names[people] = names.get(people, 0) + 1
            title = FACTIONS[people]["title"] + (f" {names[people]}" if names[people] > 1 else "")
            sides.append(dict(people=people, ai=s["level"], team=1 if s["teams"] == "all" else k + 1, name=title))
        theme = rng.choice(sorted(war_match.THEMES)) if s["theme"] == "any" else s["theme"]
        return dict(field=self.field_seed, seed=self.field_seed, theme=theme, sides=sides,
                    size=war_match.SIZES[s["size"]][len(sides) > 2])

    # -- how it went

    def happened(self, e):
        if e[0] == "made" and not self.quiet:
            t = self.w.things.get(e[1])
            if t is not None and t.owner == self.me and t.kind in ("paragon", "leviathan", "monolith"):
                BADGES.unlock("big")

    def ended(self, world, how):
        if self.quiet:
            return
        if how == "left":
            self.keep()
            return
        side = world.sides[self.me]
        BADGES.add("killed", side.tally["killed"])
        BADGES.add("ore", int(side.tally["ore"]))
        if how == "won":
            BADGES.unlock("first")
            if self.friends:
                BADGES.unlock("together")
            elif "mission" in self.playing:
                self.kept["done"][self.playing["mission"]] = self.playing["level"]
                for people in FACTIONS:
                    if all(m["id"] in self.kept["done"] for m in warstory.MISSIONS if m["people"] == people):
                        BADGES.unlock(people)
                if self.playing["level"] == "hard":
                    BADGES.unlock("hard")
            else:
                BADGES.collect("peoples", side.people)
                if any(s.ai == "brutal" for s in world.sides):
                    BADGES.unlock("brutal")
                if world.time < 480:
                    BADGES.unlock("quick")
                if side.tally["lost"] < 10:
                    BADGES.unlock("clean")
        if not self.friends:
            self.kept["battle"] = None
        self.save()

    def closed(self, how):
        """Out of a battle."""
        p = self.playing or {}
        if how == "again" and "mission" in p:
            self.mission(p["mission"])
        elif how == "again":
            self.fight(war_match.skirmish(p["plan"]), "Skirmish")
        else:
            order = [m["id"] for m in warstory.MISSIONS]
            if how == "next":
                self.pick = order[order.index(p["mission"]) + 1]
            self.page = "campaign" if "mission" in p else "title"
            if self.party.room is not None:
                self.page = "lobby"
            elif how not in ("back", "next", "lobby"):
                self.sorry = how
            self.behind_title()

    # -- the pages before a battle

    def window(self, f, title, wide=30):
        em = imgui.get_font_size()
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(em * wide, f.width * 0.95), 0))
        imgui.set_next_window_size_constraints((0, 0), (f.width, f.height * 0.96))
        imgui.set_next_window_bg_alpha(0.86)
        imgui.begin(f"{title}###page", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def title_page(self, f):
        tall = 44 * ctl.pad.scale
        self.window(f, "Skarnfall")
        imgui.text_wrapped("Three peoples, one world, and not enough of it.")
        if self.sorry:
            imgui.text_wrapped(self.sorry)
        b = self.kept["battle"]
        if b and imgui.button(f"Go on with {b['title']}", (-1, tall)):
            try:
                world = warfront.restore(b["world"])
            except war_match.together.NONSENSE:
                self.kept["battle"], self.sorry = None, "That battle can't be read any more."
            else:
                self.playing = b["playing"]
                self.fight(world, b["title"], b["me"], True)
        if imgui.button("Missions", (-1, tall)):
            left = [m["id"] for m in warstory.MISSIONS if m["id"] not in self.kept["done"]]
            self.page, self.pick, self.sorry = "campaign", (left or ["boots"])[0], ""
        if imgui.button("Against the computer", (-1, tall)):
            self.page, self.sorry = "skirmish", ""
        if imgui.button("With friends", (-1, tall)):
            self.page, self.sorry = "lobby", ""
        controls.option(ctl)
        self.options()
        BADGES.menu()
        imgui.end()

    def campaign(self, f):
        s = ctl.pad.scale
        self.window(f, "Missions", 44)
        em = imgui.get_font_size()
        done = self.kept["done"]
        imgui.begin_child("list", (em * 14, em * 21))
        for people, v in FACTIONS.items():
            imgui.text_disabled(v["title"])
            for m in (m for m in warstory.MISSIONS if m["people"] == people):
                label = f"{m['title']}{'  (done)' if m['id'] in done else ''}###{m['id']}"
                if imgui.selectable(label, self.pick == m["id"], 0, (0, 28 * s)):
                    self.pick = m["id"]
        imgui.end_child()
        imgui.same_line()
        m = warstory.BY_ID[self.pick]
        imgui.begin_child("brief", (0, em * 21))
        tex, a, b = self.scene.icon({"compact": "strider", "skarn": "brute", "lattice": "anvil"}[m["people"]])
        imgui.image(tex, (em * 5, em * 5), a, b)
        imgui.text_colored((1.0, 0.92, 0.68, 1.0), m["title"])
        imgui.text_wrapped(m["brief"])
        imgui.spacing()
        imgui.push_style_color(imgui.Col_.text, (0.65, 0.8, 0.95, 1.0))
        imgui.text_wrapped(m["hint"])
        imgui.pop_style_color()
        imgui.end_child()
        for k in warstory.LEVELS:
            if imgui.radio_button(k.capitalize(), self.level == k):
                self.level = k
            imgui.same_line()
        imgui.new_line()
        if imgui.button("Begin", (-1, 44 * s)):
            self.mission(self.pick)
        if imgui.button("Back", (-1, 36 * s)):
            self.page = "title"
        imgui.end()

    def skirmish(self, f):
        s, c = ctl.pad.scale, self.kept["set"]
        self.window(f, "Against the computer", 40)
        em = imgui.get_font_size()
        for k, v in FACTIONS.items():
            if imgui.radio_button(v["title"], c["people"] == k):
                c["people"] = k
            imgui.same_line()
        imgui.new_line()
        imgui.text_wrapped(ABOUT[c["people"]])
        plan = self.plan()
        key = (plan["field"], plan["size"], plan["theme"], len(plan["sides"]))
        if self.shown is None or self.shown[0] != key:
            field = warfield.generate(plan["field"], len(plan["sides"]), plan["size"], plan["theme"])
            self.shown = key, self.scene.card(field)
        side = min(em * 13, f.width * 0.35)
        imgui.image(self.shown[1], (side, side))
        imgui.same_line()
        imgui.begin_group()
        imgui.push_item_width(em * 10)
        for label, k, rows in (("Field", "theme",
                                THEMES), ("Size", "size", {k: k.capitalize() for k in war_match.SIZES
                                                           }), ("Level", "level", {k: k.capitalize() for k in LEVELS}),
                               ("Teams", "teams", {"each": "Each for themselves", "all": "All against you"})):
            if k == "teams" and c["rivals"] < 2:
                continue
            keys = list(rows)
            hit, at = imgui.combo(label, keys.index(c[k]), list(rows.values()))
            if hit:
                c[k] = keys[at]
        hit, n = imgui.slider_int("Opponents", c["rivals"], 1, 3)
        if hit:
            c["rivals"] = min(3, max(1, n))
        imgui.pop_item_width()
        for q in plan["sides"][1:]:
            imgui.text_disabled(q["name"])
        if imgui.button("Another field", (em * 10, 32 * s)):
            self.field_seed = random.randrange(1, 10**6)
        imgui.end_group()
        if imgui.button("Fight", (-1, 44 * s)):
            self.playing = dict(plan=plan)
            self.save()
            self.fight(war_match.skirmish(plan), "Skirmish")
        if imgui.button("Back", (-1, 36 * s)):
            self.page = "title"
        imgui.end()

    def lobby(self, f):
        if self.party.draw(f) == "back":
            self.page = "title"

    def party_take(self, deal):
        super().party_take(deal)
        self.playing, self.quiet = {}, False

    # -- each frame

    def draw(self, f):
        dt = min(f.dt, 0.1)
        ctl.update(playing=self.state == "play")
        if self.party.room is None and self.page != "lobby" and self.state in ("", "play") and friends.wanted(
                self.party.lobby, self.state == "play"):
            if self.state:
                self.quit("left")                      # (it's kept, to go on with)
            self.page = "lobby"                        # (a friend from the hub is waiting there)
        if self.state:
            self.each(f, ui, dt)
            if self.auto.due(dt):
                self.keep()
            ctl.end_frame()
            return
        self.party.listen()
        if self.state:  # (friends have begun)
            ctl.end_frame()
            return
        if not self.show.run():
            self.show.screen(f, ui, war_match.BACK)
            ctl.end_frame()
            return
        self.behind(f, dt)
        if self.w.over and self.page == "title" and self.after_show(dt):
            self.behind_title()
        ui.new_frame(f)
        if "escape" in ctl.tapped and self.page in ("campaign", "skirmish"):
            self.page = "title"
        {"title": self.title_page, "campaign": self.campaign, "skirmish": self.skirmish,
         "lobby": self.lobby}[self.page](f)
        ui.render()
        ctl.end_frame()

    def after_show(self, dt):
        self.after += dt
        if self.after > 12:
            self.after = 0.0
            return True
        return False


game = Game()
try:
    gl.run(view, game.draw)
finally:
    game.keep()  # the window closed in the middle of a battle
