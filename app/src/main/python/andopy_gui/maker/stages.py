"""What the maker's games in stages share: tower defence maps (maker/tower_play.py), race tracks
(maker/racing_play.py), platformer levels (maker/platformer_play.py), tables (maker/table_play.py), titan missions
(maker/titan_war.py), trips by plane and boat (maker/voyage_play.py), battles (maker/tactics_play.py), farms
(maker/farm_play.py), dives (maker/dive_play.py), outings (maker/fishing_play.py), runs (maker/railway_play.py), jobs
(maker/stealth_play.py), strategy battles (maker/strategy_play.py), voyages in a space simulation
(maker/cosmos_play.py), cliffs to climb (maker/climb_play.py) and wanders through the backrooms
(maker/backrooms_play.py). A game is a list of stages, each opened by the one before and worth up to three stars. Stages
has the title, the choice of stages, loading, the saved game, the menu, the
words on the screen and the script hooks; a game says how a stage is built, stepped and drawn.

    class Defence(stages.Stages):
        KIND = "map"
        def settings(self): ...            # the project's part, defaults filled in
        def list(self): ...                # its stages: dicts with a "name"
        def build(self): ...               # a generator for procgen.Loader, returning what's made
        def begin(self, made, state): ...  # starts the stage; state: what snapshot() gave, to carry on, or None
        def step(self, dt): ...            # a frame's play
        def draw_world(self, f): ...       # the 3D picture (before the ImGui frame)
        def hud(self, f): ...              # and what goes over it
        def ending(self, f): ...           # the window at a stage's end, once self.over

Hooks scripts may have in every such game: on_start(game), on_update(game, dt), on_won(game) once every stage is
won, on_save(game) and on_load(game, data).

Friends can play a stage together (maker/together.py, whose Party is self.party) in the types that say how: together is
true while they do. Nothing is saved then, there's no pause, and the host chooses the stages.
"""

import math
import random

from andopy_gui import awards, friends, imgui, prizes, procgen, rumble, saves, scene, touch
from andopy_gui.maker import runtime, saving, together


def big_text(dl, pos, colour, text, size):
    """Text at a size of its own on a draw list (plain size where the font call isn't there)."""
    try:
        dl.add_text_font_ptr(imgui.get_font(), size, pos, colour, text)
    except Exception:  # noqa: BLE001
        dl.add_text(pos, colour, text)


def clock(t, places=2):
    """1:23.45"""
    if t is None:
        return "--:--.--"
    m, s = divmod(max(0.0, t), 60.0)
    return f"{int(m)}:{s:0{3 + places if places else 2}.{places}f}"


class Stages(awards.Host):
    """A game in stages (see the module doc): frame(f) each frame, False once it stops. start: the stage to go
    straight to (the editor's Play here)."""

    KIND = "stage"
    PAD, PAD_POINTER = {"start": ("Escape", "Menu")}, False     # a gamepad's buttons in play (andopy_gui.gamepad)
    MENU_WIDE = 300
    PAD_STICK = ("w", "a", "s", "d")
    BACK = (0.07, 0.09, 0.08, 1)               # behind the title and the loading bar

    def __init__(self, project, view, ui, editor=False, start=None):
        self.project, self.view, self.ui, self.editor = project, view, ui, editor
        self.st = self.settings()
        self.pad = touch.layer(view)
        self.keys = runtime.keys_for(view)
        self.keys.lock_wanted = False
        self.scripts = runtime.Scripts(project)
        self.prepared = {}                      # (the editor keeps 3D levels a play has built: none here)
        self.flags, self.stars = {}, {}         # stars: a stage's name -> the best so far
        self.index, self.paused, self.menu_open = 0, False, False
        self.msg, self.msg_t, self.running = "", 0.0, True
        self.time, self.started, self._quiet = 0.0, False, {}
        self.loader, self._resumed, self.frame_, self._top = None, None, None, 0.0
        self.luck = random.Random()             # for scripts: with friends, everybody has the same luck
        self._mine = []                         # what this game put on the touch layer
        if not editor:
            prizes.levels(self.clears)
        self.slot = None if editor else saving.slot_for(project)
        self.cups = saving.awards_for(project, editor)
        self.auto = saves.Auto()
        self.state = "title"
        self.party = None if editor or not together.wanted(project) else together.Party(self, project)
        self.setup()
        if editor:
            self.go(int(start or 0))
        elif self.slot is None and len(self.list()) == 1 and not project.data.get("about") and not len(self.cups):
            self.go(0)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        raise NotImplementedError

    def list(self):
        raise NotImplementedError

    def setup(self):
        """Once, before the first stage: models, touch buttons."""

    def build(self):
        raise NotImplementedError

    def begin(self, made, state):
        raise NotImplementedError

    def snapshot(self):
        """The stage as it stands, as plain data to carry on from, or None (it starts afresh)."""
        return None

    def note(self):
        """A line about the saved game, for the title's Continue."""
        return f"{len(self.stars)} of {len(self.list())} won"

    def fits(self, k, state):
        """Whether a saved state is of stage k as it is now (it may have been edited since)."""
        return True

    @property
    def over(self):
        """Whether the stage has ended."""
        return False

    @property
    def windowed(self):
        """Whether a window of the game's own is open over play: the mouse is let go for it."""
        return False

    def look(self, f):
        """The camera, before the controls are read."""

    def controls(self, dt):
        """The player's keys and thumbs (not while the menu is open, nor at the end)."""

    def step(self, dt):
        """A frame's play (called while held too: see self.held)."""

    def draw_world(self, f):
        scene.clear(self.BACK)

    def hud(self, f):
        pass

    def ending(self, f):
        pass

    def let_go(self):
        """Esc: True if there was something in hand to let go of first."""
        return False

    def stopped(self):
        """The game has ended or gone back to its title: sounds and music off."""

    def new_game(self):
        """A new game was started: forget whatever is kept from stage to stage."""

    # ------------------------------------------------------------------ words, sounds, buttons
    @property
    def together(self):
        """Whether friends are playing this stage together."""
        return self.party is not None and self.party.on

    @property
    def held(self):
        """Whether play stands still: paused, or the menu is open. With friends, only until all are ready."""
        if self.together:
            return self.party.waiting
        return self.paused or self.menu_open

    def play(self, name, volume=0.8, pitch=1.0, gap=0.05, **kw):
        """A sound, unless the same one began less than gap seconds ago (twenty arrows are one sound)."""
        if self.time - self._quiet.get(name, -9.0) < gap:
            return
        self._quiet[name] = self.time
        try:
            procgen.play(name, volume, pitch * random.uniform(0.95, 1.05), **kw)
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop a game
            pass

    def say(self, text, seconds=4.0):
        self.msg, self.msg_t = str(text), seconds

    @property
    def _choose(self):
        return f"Choose {'an' if self.KIND[0] in 'aeiou' else 'a'} {self.KIND}"

    def button(self, area, name):
        """A button on the touch layer, taken off again when the game ends."""
        return self._own(self.pad.button(area, name=name))

    def stick(self, area, radius=80, name="stick"):
        return self._own(self.pad.stick(area, radius=radius, name=name))

    def on_touch(self, down, move, up, name="stages"):
        """Callbacks for the fingers no button takes, while a stage is played."""
        return self._own(self.pad.on_touch(down, move, up, name=name, claim=lambda f: self.state == "play"))

    def _own(self, region):
        region.enabled = False                  # (on while a stage is played)
        self._mine.append(region)
        return region

    # ------------------------------------------------------------------ stages
    def unlocked(self, k):
        """Whether stage k can be played: the first, and those after one that's been won."""
        return not self.st.get("unlock", True) or k == 0 or self.list()[k - 1]["name"] in self.stars

    def go(self, k, state=None):
        """Loads stage k (the loading screen follows); state: a snapshot saved on it."""
        self.index = min(max(0, int(k)), len(self.list()) - 1)
        self._resumed = state
        self.loader = procgen.Loader(self.build(), self.project.title)
        self.state = "loading"

    def _enter(self, made):
        self.loader = None
        self.paused = self.menu_open = False
        self.state = "play"
        kept, self._resumed = self._resumed, None
        self.begin(made, kept["state"] if kept is not None else None)
        if not self.started:
            self.started = True
            self.scripts.call("on_start", self)
        if self.together:
            self.party.built()
        if kept is not None:
            self.flags.clear()
            self.flags.update(kept["flags"])
            saving.scripts_loaded(self.scripts, self, kept["scripts"])
            self.say(f"Welcome back. {self.list()[self.index]['name']}.")
        else:
            self.begun(self.list()[self.index])
            self.save()

    def begun(self, spec):
        """A stage has begun afresh: its opening words, and the script's hook for it."""

    def opening(self, spec, otherwise):
        """A stage's opening words (the game's, on the first), else these."""
        self.say(spec.get("intro") or (self.st.get("intro") if self.index == 0 else "") or otherwise, 7.0)

    def clears(self):
        """What the rainbow cube (andopy_gui.prizes) would do: this stage is won, if there's one being played."""
        if self.state != "play" or self.over or self.together:
            return None
        return self._cube

    def _cube(self):
        self.menu_open = self.paused = False
        self.won(1)
        if self.index + 1 < len(self.list()):
            self.save()
            self.go(self.index + 1)
        else:
            self.leave()

    def won(self, stars):
        """The stage is won with 1 to 3 stars: kept if it's the best, and the end if it was the last."""
        names = [s["name"] for s in self.list()]
        first = not all(n in self.stars for n in names)
        name = names[self.index]
        self.stars[name] = max(self.stars.get(name, 0), int(stars))
        self.happened("level", name)
        self.cups.watch(stars=sum(self.stars.values()))
        if first and self.all_won:
            self.happened("won")
            self.scripts.call("on_won", self)

    @property
    def all_won(self):
        return all(s["name"] in self.stars for s in self.list())

    def leave(self):
        """Back to the choice of stages (or the editor, or the lobby)."""
        if self.together:
            self.party.to_lobby()
            return
        if self.editor:
            self.running = False
            return
        self.save()
        self.stopped()
        self.state, self.menu_open = "stages", False

    # ------------------------------------------------------------------ saved games
    def save(self):
        """Saves now: the stars won, and the stage as it stands."""
        if self.slot is None or not self.started or self.together:
            return False
        self.auto.t = 0.0
        state = self.snapshot() if self.state in ("play", "stages") else None
        return self.slot.write(dict({"stars": self.stars, "stage": self.list()[self.index]["name"], "state": state,
                                     "flags": saves.plain(self.flags),
                                     "scripts": saving.script_state(self.scripts, self)}, **self.keep()), self.note())

    def keep(self):
        """More to save beside the stars (a season's points): plain data, given back to kept()."""
        return {}

    def kept(self, d):
        pass

    def load(self):
        """Continues the saved game: into its stage, or the choice of stages."""
        d = self.slot.read() if self.slot is not None else None
        if not isinstance(d, dict) or "stars" not in d or "stage" not in d:
            return False
        self.stars = d["stars"]
        self.kept(d)
        k = next((i for i, m in enumerate(self.list()) if m["name"] == d["stage"]), None)
        if d["state"] and k is not None and self.fits(k, d["state"]):
            self.go(k, d)
        else:
            self.flags.update(d["flags"])
            self.state = "stages"
        return True

    # ------------------------------------------------------------------ with friends (see maker/together.py)
    def party_stages(self):
        """The stages that can be played together: their numbers."""
        return list(range(len(self.list())))

    def party_options(self, im, choice, hosting):
        ks = self.party_stages()
        if choice.get("stage") not in ks:
            if not hosting:
                return
            choice["stage"] = ks[0]
        im.set_next_item_width(-90 * self.pad.scale)
        got, k = im.combo(self.KIND.capitalize(), ks.index(choice["stage"]), [self.list()[i]["name"] for i in ks])
        if got:
            choice["stage"] = ks[k]
        self.party_more(im, choice, hosting)

    def party_more(self, im, choice, hosting):
        """More for the host to choose."""

    def party_why(self, choice, people):
        return None if choice.get("stage") in self.party_stages() else "Nothing chosen"

    def party_deal(self, choice, who):
        return dict({"stage": choice["stage"], "seed": random.randrange(1, 10 ** 6)}, **self.party_set(choice, who))

    def party_set(self, choice, who):
        """More of what the host settles before a stage: plain data."""
        return {}

    def party_take(self, deal):
        k = deal["stage"]
        if k not in self.party_stages() or type(k) is not int:
            raise ValueError("no such stage")
        together.number(deal["seed"], 0, 10 ** 6, True)
        self.party_check(deal)
        self.stopped()
        self.deal, self.stars = deal, {}
        self.luck = random.Random(deal["seed"])
        self.flags.clear()
        self.go(k)

    def party_check(self, deal):
        """Raises if party_set's part of a deal is nonsense."""

    def party_go(self):
        pass

    def party_heard(self, who, msg):
        pass

    def party_left(self, who):
        self.say(f"{self.party.names[who]} has left", 4.0)

    def party_back(self, who):
        pass

    def party_out(self, why):
        self.stopped()
        self.loader, self.state = None, "lobby"
        self.menu_open = self.paused = self.started = False

    def to_friends(self):
        """Out of your own game, which is saved, and to the lobby."""
        if self.state == "play":
            self.save()
        self.party_out("")

    def party_next(self, k):
        """The host goes on to stage k with everybody."""
        self.party.choice["stage"] = k
        self.party.deal()

    def tag(self, f, pos, who):
        """Somebody's name over a place in the world, if it can be seen."""
        at = procgen.project(self.cam, f, pos)
        if at:
            far = math.dist(pos, self.cam.position)
            if far < 160:
                together.name_tag(imgui.get_background_draw_list(), at, self.party.names[who], self.party.colour(who),
                                  max(9.0, min(16.0, 220 / max(1.0, far))) * self.pad.scale)

    def party_words(self, f):
        """What everybody's waiting for, over the picture."""
        if self.together and self.party.waiting:
            p = self.party
            late = [p.names[i] for i in p.here if i not in p.ready and i != p.me] if p.hosting else []
            text = "Waiting for " + (", ".join(late) if late else "the others")
            size, dl = imgui.calc_text_size(text), imgui.get_foreground_draw_list()
            x, y = (f.width - size[0]) / 2, f.height * 0.46
            dl.add_rect_filled((x - 14, y - 9), (x + size[0] + 14, y + size[1] + 9), imgui.color_u32(0, 0, 0, 0.7), 6.0)
            dl.add_text((x, y), imgui.color_u32(1, 1, 1, 1), text)

    # ------------------------------------------------------------------ screens
    def centred(self, f, title, width=400):
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(width * self.pad.scale, f.width * 0.94), 0))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)

    def words(self, f, y=None, wide=0.7):
        """The line said last, in the middle near the top (wide: how much of the width it may have)."""
        if self.msg_t <= 0 or not self.msg:
            return
        dl = imgui.get_background_draw_list()
        size = imgui.calc_text_size(self.msg, wrap_width=f.width * wide)
        x, y = (f.width - size[0]) / 2, self._top + 10 if y is None else y
        dl.add_rect_filled((x - 12, y - 6), (x + size[0] + 12, y + size[1] + 6), imgui.color_u32(0, 0, 0, 0.6), 6.0)
        imgui.set_next_window_pos((x, y), imgui.Cond_.always)
        imgui.set_next_window_size((f.width * wide + 8, 0))
        imgui.push_style_var(imgui.StyleVar_.window_padding, (0, 0))
        imgui.begin("##words", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_background
                    | imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
        imgui.text_wrapped(self.msg)
        imgui.end()
        imgui.pop_style_var()

    def thumb(self, btn, label, colour=(1, 1, 1)):
        """Draws a touch button (only while playing by touch, and not under the menu or a stage's end)."""
        if not self.keys.touch or not btn.enabled:
            return
        dl = imgui.get_foreground_draw_list()
        x0, y0, x1, y1 = btn.rect()
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.42, imgui.color_u32(*colour, 0.45 if btn.held else 0.2))
        w, h = imgui.calc_text_size(label)
        dl.add_text((c[0] - w / 2, c[1] - h / 2), imgui.color_u32(1, 1, 1, 0.95), label)

    def screens(self, f):
        """The menu, and the end of a stage."""
        tall = (-1, 40 * self.pad.scale)
        if self.menu_open:
            self.centred(f, f"{self.list()[self.index]['name']}###menu", self.MENU_WIDE)
            self.menu_extras()
            if imgui.button("Back to it", tall):
                self.menu_open = False
            if self.together:
                self.party_buttons(tall)
            else:
                if imgui.button(f"Start this {self.KIND} again", tall):
                    self.go(self.index)
                if self.party is not None and friends.here() and self.party_stages() and \
                        imgui.button("Play with friends", tall):
                    self.to_friends()
                if imgui.button("Back to the editor" if self.editor else self._choose, tall):
                    self.leave()
            imgui.end()
        elif self.over:
            self.ending(f)

    def menu_extras(self):
        """More for the menu's window: what there is to do, options."""

    def party_buttons(self, tall):
        """The menu's way out, with friends: the host takes everybody along."""
        if self.party.hosting:
            if imgui.button(f"Start this {self.KIND} again", tall):
                self.party_next(self.index)
            if imgui.button("Back to the lobby", tall):
                self.leave()
        elif imgui.button("Leave the game", tall):
            self.leave()

    def end_buttons(self, won, again="Play it again"):
        """The buttons under a stage's end: the next stage, this one again, or back."""
        tall = (-1, 40 * self.pad.scale)
        stages = self.list()
        if self.together:
            after = [k for k in self.party_stages() if k > self.index]
            if self.party.hosting:
                if after and imgui.button(f"On to {stages[after[0]]['name']}", tall):
                    self.party_next(after[0])
                    return
            else:
                imgui.text_disabled("The host chooses what's next.")
            self.party_buttons(tall)
            return
        if won and self.index + 1 < len(stages) and not self.editor:
            if imgui.button(f"On to {stages[self.index + 1]['name']}", tall):
                self.go(self.index + 1)
        if imgui.button(again if won else "Try again", tall):
            self.go(self.index)
        if imgui.button("Back to the editor" if self.editor else self._choose, tall):
            self.leave()
        if won and self.all_won and self.st.get("won_text"):
            imgui.text_wrapped(self.st["won_text"])

    def extras(self, f):
        """More for the window with the choice of stages (a season's table)."""

    def title_screen(self, f):
        """The title (Continue and New game), then the choice of stages."""
        scene.clear(self.BACK)
        self.ui.new_frame(f)
        self.centred(f, self.project.title + "###title", 440)
        stages = self.list()
        if self.state == "title":
            if self.project.data.get("about"):
                imgui.text_wrapped(self.project.data["about"])
            rumble.option()
            self.cups.menu(40 * self.pad.scale)
            pick = saves.menu(self.slot)
            if pick == "new" or pick == "continue" and not self.load():
                self.stars = {}
                self.flags.clear()
                self.new_game()
                if self.slot is not None:
                    self.slot.clear()
                if len(stages) == 1:
                    self.go(0)
                else:
                    self.state = "stages"
            if self.party is not None and self.party_stages() and imgui.button("Play with friends",
                                                                               (-1, 40 * self.pad.scale)):
                self.state = "lobby"
        else:
            for i, m in enumerate(stages):
                n = self.stars.get(m["name"])
                note = f"{n} of 3 stars" if n else "" if self.unlocked(i) else "win the one before first"
                imgui.begin_disabled(not self.unlocked(i))
                if imgui.button(m["name"] + (f"   ({note})" if note else "") + f"###stage{i}",
                                (-1, 42 * self.pad.scale)):
                    self.go(i)
                imgui.end_disabled()
            self.extras(f)
        imgui.end()
        self.ui.render()

    # ------------------------------------------------------------------ each frame
    def frame(self, f):
        """Steps and draws one frame; False once the game should stop."""
        if not self.running:
            return False
        dt = min(f.dt, 0.05)
        self.time += dt
        self.msg_t -= dt
        self.frame_ = f
        self.keys.pads.bind(self.PAD, pointer=self.PAD_POINTER, stick_keys=self.PAD_STICK)
        playing = self.state == "play" and not self.menu_open and not self.over
        self.keys.update(playing=playing and not self.windowed)
        for region in self._mine:
            region.enabled = playing
        if self.party is not None:
            self.party.listen()
            self.paused = self.paused and not self.together
            if not self.together and self.state in ("title", "stages", "play") and self.party_stages() and \
                    friends.wanted(self.party.lobby, self.state == "play"):
                self.to_friends()
        if self.state == "lobby":
            scene.clear(self.BACK)
            self.ui.new_frame(f)
            if self.party.draw(f) == "back":
                self.stars, self.state = {}, "title"
            self.ui.render()
            self.keys.end_frame()
            return self.running
        if self.state in ("title", "stages"):
            self.title_screen(f)
            self.keys.end_frame()
            return self.running
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, self.ui, self.BACK, self.list()[self.index]["name"])
                self.keys.end_frame()
                return True
            self._enter(self.loader.result)
        self.look(f)
        if not self.menu_open and not self.over:
            self.controls(dt)
        self.step(dt)
        self.cups.watch(flags=self.flags)
        if self.slot is not None and not self.over and self.auto.due(dt):
            self.save()
        self.draw_world(f)
        self.ui.new_frame(f)
        self.hud(f)
        self.party_words(f)
        self.screens(f)
        self.ui.render()
        if self.keys.tap("escape") and not self.let_go():
            if self.editor:
                self.running = False
            else:
                self.menu_open = not self.menu_open
        self.keys.end_frame()
        if not self.running:
            self.finish()
        return self.running

    def finish(self):
        """Lets go of the touches and the sounds (the editor calls this when play stops)."""
        for region in self._mine:
            self.pad.remove(region)
        self._mine = []
        self.keys.pads.bind(None)
        self.keys.update(playing=False)
        self.stopped()
        if self.party is not None:
            self.party.leave()
        self.running = False


def play(game, project, title=None):
    """Plays a project in stages (game: its Stages class) in a window of its own."""
    from andopy_gui import gl
    view = gl.window(title or project.title)
    ui = imgui.Renderer(view)
    run = game(project, view, ui)
    try:
        gl.run(view, run.frame)
    finally:
        run.save()                             # the window closed in mid-play
        if run.party is not None:
            run.party.leave()


def star_row(got, of=3, size=14):
    """A row of stars in the current window: those got in gold, the rest in grey."""
    dl, (x, y) = imgui.get_window_draw_list(), imgui.get_cursor_screen_pos()
    for k in range(of):
        cx, cy = x + size * (1.1 + 2.4 * k), y + size * 1.1
        pts = [(cx + math.sin(a * math.pi / 5) * size * (1.0 if a % 2 == 0 else 0.45),
                cy - math.cos(a * math.pi / 5) * size * (1.0 if a % 2 == 0 else 0.45)) for a in range(10)]
        colour = imgui.color_u32(1.0, 0.82, 0.25, 1.0) if k < got else imgui.color_u32(0.35, 0.35, 0.38, 1.0)
        for a in range(10):
            dl.add_triangle_filled((cx, cy), pts[a], pts[(a + 1) % 10], colour)
    imgui.dummy((size * 2.4 * of, size * 2.3))
