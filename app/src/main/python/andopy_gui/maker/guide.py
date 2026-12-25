"""The first-run guide of the game maker's editor: a card beside the panel that goes from an empty game to one worth
playing, a step at a time, watching what's done and showing where.

    guide = Guide(editor, new=True)     # new: the game was made for this ("Make your first game")
    guide.draw(f)                       # each frame, in the editor's ImGui frame
    guide.mark("kind")                  # after a widget: it's outlined if it's what the step is about
    guide.played()                      # a try of the game is over

A step is done when the game shows it, however it was brought about, so somebody who runs ahead or wanders off is
never told to do a thing twice. "Do it for me" does a step, "Skip" leaves it. Games on generated levels have one list
of steps (LEVELS), and the rest, whose tabs differ, a shorter one (OTHERS).
"""
import copy
import math

from andopy_gui import imgui, procgen
from andopy_gui.maker import history
from andopy_gui.maker import project as proj

HELLO = "Welcome! Mind the dark. The way out is at the far end."


class Step:
    """title, words (format()ted with the editor's tab and mode), tab to be on, mark (the widget it's about), done(ed,
    was) with was the look() of the game when the guide or the step began, and do(ed), or None if it can't be done for
    you."""

    def __init__(self, title, words, tab=None, mark=None, done=None, do=None, since="start"):
        self.title, self.words, self.tab, self.mark = title, words, tab, mark
        self.done, self.do, self.since = done, do, since


def _people(ed):
    return [e for lv in ed.project.levels for e in lv["entities"] if e["kind"] == "npc"]


def look(ed):
    """What the steps go by, as it is now (a copy: they're set against what it was)."""
    d = ed.project.data
    part = {k: v for k, v in d.items() if k not in ("title", "about", "editor", "levels", "saves", "friends", "awards")}
    return copy.deepcopy(dict(
        eye=(ed.yaw, ed.pitch, ed.dist, *(float(v) for v in ed.target)), title=d["title"],
        places=[lv["generator"] for lv in d["levels"]], foes=[lv["encounters"] for lv in d["levels"]],
        levels=len(d["levels"]), people=len(_people(ed)),
        said=[line for e in _people(ed) for line in e["props"].get("lines") or []],
        stood=[e["pos"] for e in _people(ed)], part=part, played=ed.guide.tries if ed.guide is not None else 0))


def _turned(ed, was):
    return any(abs(a - b) > c for a, b, c in zip(look(ed)["eye"], was["eye"], (15, 10, 3, 2, 2, 2)))


def _changed(key):
    """Whether somebody's changed it (the editor's fields round their numbers by themselves)."""
    return lambda ed, was: not history.same(was[key], look(ed)[key])


def _more(key):
    return lambda ed, was: look(ed)[key] > was[key]


def _do_look(ed):
    ed.yaw, ed.pitch = ed.yaw + 60.0, 40.0


def _do_place(ed):
    gen = ed.spec["generator"]
    new = "castle/keep" if gen["asset"] != "castle/keep" else "tomb/tomb"
    gen.update(asset=new, variant=None, params={})
    ed.edited()


def _do_foes(ed):
    enc = ed.spec["encounters"]
    enc.update(on=True, density=0.35 if float(enc.get("density", 0.6)) > 0.4 else 0.6)
    ed.edited()


def _do_person(ed):
    ed.add_entity("npc")


def _pick(ed):
    """Has a person chosen, on the level that's shown."""
    ents = ed.spec["entities"]
    k = next((i for i, e in enumerate(ents) if e["kind"] == "npc"), None)
    if k is None:
        ed.add_entity("npc")
        k = len(ents) - 1
    ed.sel = k
    return ents[k]


def _do_words(ed):
    _pick(ed)["props"].update(lines=[HELLO], generated=False)


def _do_move(ed):
    e = _pick(ed)
    lv, at = ed.built.get(ed.k), ed.where(e)
    for k in range(8):                                          # a step to a side where there's floor
        a = math.pi * k / 4
        to = at.copy()
        to[0], to[2] = at[0] + 1.6 * math.sin(a), at[2] + 1.6 * math.cos(a)
        spot = lv.floor(to, radius=0.6) if lv is not None else to
        if spot is not None and abs(float(spot[1] - at[1])) < 0.6:
            break
    e["pos"] = [round(float(e["pos"][n] + spot[n] - at[n]), 2) for n in range(3)] if spot is not None else \
        [e["pos"][0] + 1.0, *e["pos"][1:]]


def _do_title(ed):
    ed.project.data["title"] = "The Long Way Down"


def _do_level(ed):
    names = {lv["name"] for lv in ed.project.levels}
    n = next(k for k in range(2, 999) if f"Level {k}" not in names)
    ed.project.levels.append(proj.new_level(f"Level {n}", "tomb/tomb", seed=n))
    ed.select_level(len(ed.project.levels) - 1)


PLAY = "Stop, or Escape, brings you back."
BACK = "Escape brings you back, or the menu's \"Back to the editor\"."
LAST = Step("That's a game",
            "It's saved in its folder. On the Game tab, Achievements gives players something to aim for, and Export "
            "makes a folder that runs on its own. Scripts are Python, for things of your own invention. For other "
            "sorts of game, change the play mode, or start from a preset and take it to pieces.", "Game", "export")
LEVELS = [
    Step("Look round", "This is your first level: a dungeon nobody has seen before, made from a number. Drag to turn "
         "it, and pinch or roll the wheel to come closer.", None, None, _turned, _do_look, "step"),
    Step("Choose a place", "Kind is what the level is: a castle, a tomb, a ship, a village... Pick one, or press "
         "Reroll for another of the same kind.", "Level", "kind", _changed("places"), _do_place),
    Step("Foes and treasure", "They're placed for you: red posts are foes, yellow ones treasure. Change their level, "
         "or how many there are.", "Level", "foes", _changed("foes"), _do_foes),
    Step("Try it", "Play level puts you in it, as a player would be. Find the way out, or just look about. " + PLAY,
         None, "play level", _more("played"), lambda ed: ed.play(ed.k, here=True)),
    Step("Add somebody", "Things are what you place by hand. Choose \"npc\", somebody to talk to, and press Add.",
         "Things", "add", _more("people"), _do_person),
    Step("Give them something to say", "With them chosen, write in Lines, a line for each time they're spoken to, and "
         "take the tick off Generated.", "Things", "lines", _changed("said"), _do_words),
    Step("Put them where you like", "Drag them over the floor in the view. Under a roof? \"2D map\", at the top "
         "right, shows what's inside.", "Things", None, _changed("stood"), _do_move, "step"),
    Step("Another level", "Press New level: whoever finds the way out of one comes into the next.", "Level",
         "new level", _more("levels"), _do_level),
    Step("Name it", "Give your game a title. It's what players see first.", "Game", "title", _changed("title"),
         _do_title),
    Step("Play it through", "Play game starts at the beginning, as players will. " + PLAY, None, "play game",
         _more("played"), lambda ed: ed.play(0), "step"),
    LAST]
OTHERS = [
    Step("What there is", "{mode}. The {tab} tab has what this sort of game is made of, and the view beside it shows "
         "the one that's chosen.", "{tab}", None, lambda ed, was: ed.tab == ed.guide.tab,
         lambda ed: ed.guide.show()),
    Step("Change something", "Anything on the {tab} tab, or in the view. Undo takes it back, as far as you like.",
         "{tab}", None, _changed("part")),
    Step("Try it", "Play here starts with the one that's chosen. " + BACK, None, "play level", _more("played"),
         lambda ed: ed.play(ed.k, here=True)),
    Step("Name it", "Give your game a title. It's what players see first.", "Game", "title", _changed("title"),
         _do_title),
    LAST]


class Guide:
    WAIT = 1.0                                                  # how long a step that's done stays, to be seen

    def __init__(self, editor, new=False):
        self.ed, self.new = editor, new
        self.tries, self.k, self.t, self.over = 0, 0, 0.0, False
        self.steps, self.jump, self.passed = None, True, set()  # passed: the steps done or skipped
        self.was = self.then = None
        self.marked = self.seen = False         # whether what it's about is in view, this frame and last

    def _begin(self):
        """Takes note of how things stand, and starts on the first step there's anything to do in."""
        self.kind = self.kind_now()
        self.steps, self.k, self.passed = list(OTHERS if self.kind != "levels" else LEVELS), 0, set()
        if self.ed.project.mode == "commander":                 # (nobody to talk to: it's all soldiers)
            self.steps = [s for s in LEVELS if s.mark not in ("add", "lines") and s.title != "Put them where you like"]
        self.then, self.was = look(self.ed), look(self.ed)
        if self.new and self.kind == "levels":                  # (opened again: what isn't as it began is done)
            empty = proj.default_data(title=self.was["title"])
            self.was.update(places=[empty["levels"][0]["generator"]], levels=1, people=0,
                            foes=[empty["levels"][0]["encounters"]], said=[])
            done = [n for n, s in enumerate(self.steps) if s.done and s.since == "start" and s.done(self.ed, self.was)]
            self.k = max(done) + 1 if done else 0
            self.passed = set(range(self.k))
        self.jump = True

    def kind_now(self):
        return "levels" if self.ed.map_side is None else self.ed.project.mode

    @property
    def tab(self):
        """The tab that has what this sort of game is made of."""
        ed = self.ed
        return "World" if ed.rpg is not None else "Galaxy" if ed.space is not None else \
            ed.stager.TAB if ed.stager is not None else "Level"

    @property
    def step(self):
        return self.steps[self.k] if self.steps else None

    def words(self, text):
        return text.format(tab=self.tab, mode=proj.MODE_NAMES[self.ed.project.mode]) if "{" in text else text

    # -- told by the editor

    def played(self):
        self.tries += 1

    def mark(self, name):
        """After a widget, or a tab's: outlines it if the step is about it."""
        s = self.step
        if s is None or self.over or s.mark != name and name != f"tab:{self.words(s.tab or '')}":
            return
        if name.startswith("tab:"):
            if self.ed.tab == name[4:]:                         # (we're on it: the widget itself is marked)
                return
        elif self.jump:
            imgui.set_scroll_here_y(0.4)
            self.jump = False
        a, b = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        self.marked = imgui.is_item_visible()
        glow = 0.55 + 0.45 * math.sin(self.ed.t * 5.0)
        colour = imgui.get_color_u32((1.0, 0.8, 0.25, glow))
        imgui.get_window_draw_list().add_rect((a[0] - 3, a[1] - 2), (b[0] + 3, b[1] + 2), colour, 4.0,
                                              thickness=2.5 * self.ed.pad.scale)

    def show(self):
        """Goes to where the step is done."""
        if self.step.tab:
            self.ed.tab = self.words(self.step.tab)
        if self.step.mark == "lines":
            _pick(self.ed)
        self.jump = True

    # -- going on

    def done(self):
        s = self.step
        return s.done is not None and s.done(self.ed, self.was if s.since == "start" else self.then)

    def next(self):
        self.passed.add(self.k)
        self.k, self.t = self.k + 1, 0.0
        while self.k < len(self.steps) - 1 and self.steps[self.k].since == "start" and self.done():
            self.passed.add(self.k)                             # (they've run ahead)
            self.k += 1
        if self.k >= len(self.steps):
            self.finish()
            return
        self.then, self.jump = look(self.ed), True
        if self.step.tab and self.ed.tab != self.words(self.step.tab) and self.new:
            self.show()

    def finish(self):
        """Enough: it's put away until it's asked for."""
        self.over, self.ed.guide = True, None
        self.ed.guided(False)

    def step_on(self, dt):
        if self.steps is None or self.kind != self.kind_now():
            self._begin()
        if self.done() and not imgui.is_any_item_active() and not self.ed.fingers:
            if self.t == 0.0:
                procgen.play("ui_confirm", 0.3)
            self.t += max(dt, 1e-3)
            if self.t > self.WAIT:
                self.next()

    def draw(self, f):
        """The card, over the view."""
        ed, k = self.ed, self.ed.pad.scale
        self.step_on(min(f.dt, 0.05))
        self.seen, self.marked = self.marked, False
        if self.over:
            return
        s, room = self.step, f.width - ed.panel_w
        wide = min(room - 12, 430 * k)
        imgui.set_next_window_pos((ed.panel_w + room / 2, f.height - 10), imgui.Cond_.always, (0.5, 1.0))
        imgui.set_next_window_size((wide, 0), imgui.Cond_.always)
        imgui.set_next_window_bg_alpha(0.93)
        imgui.begin("##guide", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_saved_settings)
        done = self.t > 0
        imgui.text_disabled(f"Step {self.k + 1} of {len(self.steps)}")
        imgui.text_colored((0.6, 0.95, 0.6, 1.0) if done else (1.0, 0.85, 0.4, 1.0),
                           s.title + (": done" if done else ""))
        imgui.text_wrapped(self.words(s.words))
        last = self.k == len(self.steps) - 1
        buttons = [("Finish", self.finish)] if last else [("Next" if done else "Skip", self.next)]
        if s.do is not None and not done:
            buttons.insert(0, ("Do it for me", lambda: s.do(ed)))
        if s.tab and ed.tab != self.words(s.tab) or s.mark and not self.seen:
            buttons.insert(0, ("Show me", self.show))
        if not last:
            buttons.append(("Close", self.finish))
        each = (wide - 16 - 8 * (len(buttons) - 1)) / len(buttons)
        for n, (name, does) in enumerate(buttons):
            if n:
                imgui.same_line()
            if imgui.button(f"{name}##guide", (each, 34 * k)):
                does()
        imgui.end()
