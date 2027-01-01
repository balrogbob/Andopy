"""Plays a space simulation project (mode "cosmos"): its voyages in turn, each a galaxy to live in: fly, trade, fight,
dock, land and walk.

    from andopy_gui.maker import cosmos_play
    game = cosmos_play.Voyages(project, view, ui)
    gl.run(view, game.frame)

The controls are cosmos_game's, with Tab for the pages, M the map and Esc the menu. What's
on the screen is maker/cosmos_game.py, cosmos_view.py and cosmos_menu.py, and the rules are maker/cosmos.py over
procibattle's universe, skirmish and outland.

Scripts may have these hooks, called with this Voyages (game.u is the universe.Universe: places, systems, you; game.sc
the skirmish.Scene round your ship; game.land the outland.Outland you're on, or None): on_start(game), on_voyage(game,
spec) as each begins, on_step(game, title) as a step of its story does, on_kill(game) when a ship's seen off, on_dock
(game, place), on_land(game, world), on_system(game, name) when you've gone through a gate, on_job(game) when one's
paid, on_found(game) for something adrift, on_landmark(game), on_species(game) and on_lore(game) on foot, on_sold(game,
credits), on_bought(game, kind) for a ship, on_voyage_won(game, stars), on_lost(game), on_update(game, dt), on_won(game)
once every voyage is made, and on_save(game) and on_load(game, data). game.say(text) puts up a line, game.tell(text) one
in the list of news, game.speak(who, words) has somebody say something, game.pay(credits, why) gives you money,
game.send(ships, name, whose) has ships come for you, and game.flags is a dict that's saved.

And, with what the voyage doesn't leave out: on_tamed(game), on_cave(game), on_dug(game), on_cleared(game) for a camp
or a nest, on_crafted(game, item), on_raised(game, work), on_mech(game, kind) and on_stolen(game, kind),
on_claimed(game, kind) for a ship that was somebody's, on_seized(game, kind) and on_built(game, kind) for stations,
on_hired(game, job), on_research(game, tech), on_race(game, kind) and on_race_won(game, league), on_city(game, name),
on_friend(game), on_arrested(game), on_crime(game, people), on_augment(game, slot), on_borg(game, who),
on_prototype(game, kind), on_genome(game, what), on_realm(game), on_annexed(game, system), on_fell(game, system) and
on_ally(game, people). Of the hollow world: on_woken(game), on_lance_built(game), on_lance(game, "ship" or "place"),
on_warp(game, system), on_grey(game, wave) as they come, on_world_lost(game), on_world_retaken(game),
on_grey_beaten(game), then on_prize(game) as the Prometheus is yours, and on_beam(game, class) as she beams a ship.
on_clan_beaten(game, name) as the last ship of a pirate clan is gone.
Whatever else procibattle.universe notes comes to on_note(game, what, which), as all of these
do. game.allow("racing", False) leaves a feature out from then on, and game.allow("racing") puts it back.

Up to four can be in the one galaxy (maker/cosmos_company.py has what's shared). Everybody runs the hooks for what they
did themselves, on their own device, and game.pay gives to them alone; game.company.friends says who else there is.
"""
import json

from andopy_gui import _platform, imgui, rumble
from andopy_gui.maker import cosmos, cosmos_company, cosmos_game, cosmos_tale, onarm, stages, together
from procibattle import universe as U

HOOKS = {
    "kill": "on_kill", "job": "on_job", "find": "on_found", "site": "on_landmark", "species": "on_species",
    "lore": "on_lore"
}  # what's been done: whose hook it is
NOTES = {
    "tame": "on_tamed", "cave": "on_cave", "dig": "on_dug", "clear": "on_cleared", "craft": "on_crafted",
    "raised": "on_raised", "mech": "on_mech", "steal": "on_stolen", "claim": "on_claimed", "seize": "on_seized",
    "built": "on_built", "hire": "on_hired", "research": "on_research", "race": "on_race", "won_race": "on_race_won",
    "city": "on_city", "friend": "on_friend", "arrested": "on_arrested", "crime": "on_crime", "augment": "on_augment",
    "convert": "on_borg", "prototype": "on_prototype", "genome": "on_genome", "realm": "on_realm",
    "annex": "on_annexed", "fell": "on_fell", "ally": "on_ally",
    "wake": "on_woken", "armed": "on_lance_built", "lance": "on_lance", "warp": "on_warp", "grey_came": "on_grey",
    "lost_hollow": "on_world_lost", "retook": "on_world_retaken", "beat_grey": "on_grey_beaten",
    "prometheus": "on_prize", "beam": "on_beam", "clan": "on_clan_beaten"
}  # what the universe notes: whose hook it is
PLAIN = {"on_tamed", "on_cave", "on_dug", "on_cleared", "on_friend", "on_arrested", "on_realm",
         # (told no more)
         "on_woken", "on_lance_built", "on_world_lost", "on_world_retaken", "on_grey_beaten", "on_prize"}
CUPS = {"job", "find", "site", "species", "lore", "scan", "mine", "work", "tale"}  # for achievements of "quest"
CUPS_NOTED = set(NOTES)  # (and all of these)


class _Helm(cosmos_game.Voyage):
    """The galaxy on the screen, telling its game what goes on."""

    def __init__(self, game):
        self.game = game
        super().__init__(game.view, game.keys, own=game._own)
        self.wrist_menu = onarm.read(game.project) or ""

    def save(self):
        self.saved = 0.0
        self.game.save()

    def did(self, what, n=None):
        self.game.did(what, n)

    def tale_said(self, who, text, stage):
        super().tale_said(who, text, stage)
        self.game.scripts.call("on_step", self.game, stage["title"])

    def bind(self):
        """(The game binds the pads: it's told which buttons do what.)"""
        kind = "deck" if self.mode in ("deck", "aboard") else self.mode
        self.game.PAD = cosmos_game.PADS[kind]
        return kind

    def play(self, dt):
        if self.mates is not None and (self.game.menu_open or self.game.over):
            return  # (it goes on without your hands)
        if "escape" not in self.ctl.tapped:  # (that's the game's menu)
            super().play(dt)

    def finished(self, by):
        self.game.slain(by)

    def leaving(self):
        g = self.game
        if imgui.button("The menu", (-1, 36 * g.pad.scale)):
            self.shut()
            g.menu_open = True


class Voyages(stages.Stages):
    KIND = "voyage"
    PAD = cosmos_game.PADS["fly"]
    BACK = (0.02, 0.03, 0.06, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return cosmos.settings(self.project)

    def list(self):
        return self.st["voyages"]

    def setup(self):
        self.keys.lock_wanted = True
        self.u, self.ended, self.staying, self.was, self.heard = None, None, False, "play", []
        self.light = _platform.on_android()
        self.company, self.deal, self._kept = None, None, False
        self._own, self._brought = False, {}  # your own voyage (own_voyage()); what guests have brought, by who
        self.helm = _Helm(self)
        self.helm.speak = bool(self.st["talk"])
        look = self.project.data.get("look") or {}
        if look.get("style") == "texel":
            self.helm.texels, self.helm.lined = int(look.get("pixels", 256)), bool(look.get("outlines", True))

    sc = property(lambda self: self.helm.sc)
    land = property(lambda self: self.helm.land)

    @property
    def spec(self):
        return self.list()[self.index]

    def unlocked(self, k):
        """(One with no end to it holds nothing up.)"""
        before = k - 1
        while before >= 0 and self.list()[before]["goal"] == "free":
            before -= 1
        return not self.st["unlock"] or before < 0 or self.list()[before]["name"] in self.stars

    @property
    def all_won(self):
        ends = [s["name"] for s in self.list() if s["goal"] != "free"]
        return bool(ends) and all(n in self.stars for n in ends)

    def build(self):
        U.adjust(self.st["peoples"])
        helm, spec = self.helm, self.spec
        kept = self._resumed["state"] if self._resumed is not None else None
        new, helm.mates, self.company = kept is None, None, None
        if self.together and "u" in self.deal:
            u, new = cosmos_company.universe(self.deal, self.party.seat(self.party.me), spec, self.st["peoples"])
        elif kept is not None:
            u = U.Universe.from_dict(kept["u"])
        else:
            u = cosmos.make(spec, self.st["peoples"])
        kind = cosmos_tale.Tale
        if self.together:  # (before there's a Scene: it asks who else is about)
            self.company = helm.mates = cosmos_company.Company(self, self.deal)
            self.company.begin(u, new)
            kind = kind if self.company.hosting or self.company.race else cosmos_company.Followed
        helm.tale = kind(cosmos.tale(spec, self.st) if spec["goal"] == "story" else None)
        helm.pic.detail = helm.pic.store.detail = helm.pic.view.detail = 0.5 if self.light else 1.0
        start = None if not new else "settler" if spec["begin"] == "foot" else "pilot"
        yield from helm.lay_out(u, start)
        return u

    def begin(self, made, state):
        self.u, self.ended, self.staying = made, None, bool(state and state["staying"])
        self.heard, made.heard = [], self._note
        self.helm.arrive()

    def _note(self, what, which, n):
        self.heard.append((what, which))
        if self.company is not None:
            self.company.noted(what, which, n)

    def begun(self, spec):
        if spec["goal"] != "story" or spec["intro"]:
            self.opening(spec, f"{spec['name']}. {cosmos.words(spec)}" +
                         (f" within {spec['limit']} minutes." if spec["limit"] else "."))
        self.scripts.call("on_voyage", self, spec)

    def snapshot(self):
        if self.u is None or self.ended or self.helm.sc is None:
            return None
        return {"key": cosmos.key(self.spec), "u": self.helm.to_dict(), "staying": self.staying}

    def save(self):
        """(What was saved before you went boarding stays, till you're back or it's over.)"""
        if self.together:
            return self.company is not None and self.company.hosting and self.company.keep()
        if self.ended is None and self.u is not None and self.helm.committed:
            return False
        self._own = False
        return super().save()

    def fits(self, k, state):
        return state.get("key") == cosmos.key(self.list()[k])

    def keep(self):
        return {"light": self.light}

    def kept(self, d):
        self.light = bool(d.get("light", self.light))

    def note(self):
        if self.u is None or self.state != "play" or self.ended or self.helm.sc is None:
            return super().note()
        return f"{self.spec['name']}: {self.helm.where()}, {cosmos_game.credits(self.u.you.money)} credits"

    @property
    def over(self):
        return self.ended is not None

    @property
    def windowed(self):
        return self.helm.state != "play"

    # ------------------------------------------------------------------ playing
    def look(self, f):
        self.was = self.helm.state

    def step(self, dt):
        helm = self.helm
        if self.held or self.over and not self.together:
            return
        helm.frame_begin(dt)
        helm.bind()
        if self.company is not None:
            self.company.step(dt)
        else:
            you = self.u.you
            you.more["played"] = you.more.get("played", 0.0) + dt
        self._noted()
        self.scripts.call("on_update", self, dt)
        if self.company is not None:
            if not self.staying and not self.over and helm.state != "read" and self.company.settled():
                self._end(self.company.over == "won")
        elif not self.staying and helm.state == "play" and helm.then is None:
            self._settle()

    def _noted(self):
        """Tells the scripts what's been noted since the last frame. (Not there and then: the rules are at work.)"""
        some, self.heard = self.heard[:200], self.heard[200:]
        u, call = self.u, self.scripts.call
        for what, which in some:
            which = str(which)
            if what in ("annex", "fell", "warp"):
                which = u.systems[int(which)].name if which.isdigit() else which
            elif which in u.places:
                which = u.places[which].name
            hook = NOTES.get(what)
            if what in CUPS_NOTED:
                self.happened("quest", what)
            if hook in PLAIN:
                call(hook, self)
            elif hook:
                call(hook, self, which)
            call("on_note", self, what, which)

    def _settle(self):
        """The goal reached, or out of time?"""
        spec, u = self.spec, self.u
        if spec["goal"] == "free":
            return
        got, n = cosmos.progress(u, spec)
        took = cosmos.minutes(u)
        if got >= n or spec["limit"] and took >= spec["limit"]:
            self._end(got >= n)

    def _end(self, won):
        """That's the voyage."""
        if won and not (self.company is not None and self.company.lost_to()):
            stars = cosmos.stars(self.spec, cosmos.minutes(self.u))
            self.ended = "won"
            self.play("level_up", 0.7)
            rumble.play("success")
            self.scripts.call("on_voyage_won", self, stars)
            self.won(stars)
        else:
            self.ended = "lost"
            self.play("fail", 0.6)
            self.scripts.call("on_lost", self)
        if self.helm.state != "play" and self.company is not None:
            self.helm.shut()
        self.save()

    def slain(self, by):
        """You've died aboard somebody else's ship: that voyage is over, and so is its save."""
        self.ended, self.helm.state = "slain", "play"
        self.scripts.call("on_lost", self)
        self.save()

    def did(self, what, n=None):
        """Something's been done."""
        u, call = self.u or self.helm.u, self.scripts.call
        if u is None or self.state != "play":
            return
        if what == "money":
            self.cups.watch(gold=max(0, int(u.you.money)))
            return
        if what in CUPS:
            self.happened("quest", what)
        if what == "kill":
            self.happened("kill", "ship")
        elif what == "ship":
            kind = u.you.ships[-1].kind
            self.happened("item", kind)
            call("on_bought", self, kind)
        elif what == "dock":
            call("on_dock", self, u.places[u.you.place].name)
        elif what == "land":
            self.happened("quest", "land")
            call("on_land", self, self.helm.land.info["name"])
        elif what == "systems":
            self.happened("quest", "system")
            call("on_system", self, u.system.name)
        elif what == "sold":
            call("on_sold", self, n)
        if what in HOOKS:
            call(HOOKS[what], self)

    # ------------------------------------------------------------------ for scripts
    def tell(self, text, good=True):
        """A line in the list of news at the side."""
        self.helm.note(str(text), good)

    def speak(self, who, words):
        """Somebody says something."""
        self.helm.said(str(who), str(words))

    def pay(self, credits, why=""):
        """Money for you (or from you, down to none)."""
        self.u.you.money = max(0.0, self.u.you.money + credits)
        if why:
            self.tell(f"{why}: {cosmos_game.credits(credits)} credits", credits >= 0)

    def allow(self, what, on=True):
        """Has a feature (procibattle.features) in the game from now on, or leaves it out."""
        self.u.turn(what, on)

    def send(self, ships, name="Stranger", whose="reavers", says=None, far=7000.0):
        """Ships come for you, if you're out in one: whether they do."""
        if self.helm.mode != "fly" or self.helm.parked:
            return False
        self.helm.sc.ambush(list(ships), far, name, whose, says)
        return True

    def let_go(self):
        return self.was != "play"

    def stopped(self):
        self.helm.stop_sounds()
        if self.company is not None:
            self.company.end()
            self.company = self.helm.mates = None

    # ------------------------------------------------------------------ with friends (see maker/cosmos_company.py)
    def kept_together(self):
        """The last voyage with friends that this device hosted, or None."""
        if self._kept is False:
            slot = cosmos_company.slot_for(self)
            d = slot.read() if slot is not None else None
            self._kept = d if isinstance(d, dict) and "roll" in d else None
        return self._kept

    def own_voyage(self):
        """Your own voyage that was saved, as kept_together() has one: {"key", "u", "roll", "yous", "session"}."""
        if self._own is False:
            self._own, d = None, self.slot.read() if self.slot is not None else None
            state = d.get("state") if isinstance(d, dict) else None
            if isinstance(state, dict) and "u" in state and "key" in state:
                u = state["u"]
                self._own = {"key": state["key"], "u": cosmos_company.numbered(json.loads(json.dumps(u)), {}),
                             "roll": ["you"], "yous": {"you": cosmos_company.pack(u["you"])}, "session": 0}
        return self._own

    def party_brings(self):
        """(a guest's) What you have, for the host to let you have there."""
        own = self.own_voyage()
        mine = cosmos_company.brings(cosmos_company.unpack(own["yous"]["you"])) if own is not None else None
        text = cosmos_company.pack({"key": own["key"], "you": mine}) if mine is not None else ""
        return text if len(text) < cosmos_company.MOST / 4 else None

    def party_wish(self, who, what):
        if type(what) is dict and type(what.get("brings")) is str and len(what["brings"]) < cosmos_company.MOST / 4:
            self._brought[who] = what["brings"]

    def party_more(self, im, choice, hosting):
        if choice.get("stage") in self.party_stages():
            cosmos_company.chosen(im, self, choice, hosting)

    def party_set(self, choice, who):
        people = self.party.room.people
        some, key = [], cosmos.key(self.list()[choice["stage"]])
        for i in who:
            try:                                         # (of this same galaxy, or it's no good here)
                d = cosmos_company.unpack(self._brought[i])
                some.append(cosmos_company.pack(d["you"]) if d["key"] == key else None)
            except together.NONSENSE:
                some.append(None)
        return cosmos_company.settle(self, choice, [people[i].name for i in who], some)

    def party_check(self, deal):
        cosmos_company.checked(deal, self.list()[deal["stage"]], self.st["peoples"])

    def party_go(self):
        if self.party.time() > 1.0 and self.company is not None:
            self.company.late()

    def party_heard(self, who, msg):
        if self.company is not None and type(msg) is dict:
            self.company.heard(who, msg)

    def party_left(self, who):
        super().party_left(who)
        if self.company is not None:
            self.company.left(who)

    def party_back(self, who):
        if self.company is not None:
            self.company.back(who)

    def party_out(self, why):
        super().party_out(why)
        self.u, self.ended, self._kept, self._own = None, None, False, False
        self.party.choice.pop("again", None)

    def party_next(self, k):
        self.party.choice["again"], self._kept = False, None
        super().party_next(k)

    def finish(self):
        super().finish()
        w = self.helm.arm.wrist
        w.menu, w.open = None, False
        self.helm.pic.close()
        self.helm.pic.store.close()
        if not self.editor:  # (it has them by the names they have in the game)
            U.adjust()

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.helm.draw_world(f)

    def hud(self, f):
        helm, clear = self.helm, not self.menu_open and not self.over
        if clear and helm.state == "play":
            helm.goal = "" if self.staying else self._short()
            helm.hud(f)
            self.words(f, f.height * 0.3, 0.6)
        elif clear and helm.state == "menu" and self.was == "menu":
            helm.menu(f)
        elif clear and helm.state == "read":
            helm.read(f)

    def _short(self):
        """How it's going, in a few words."""
        if self.company is None:
            return cosmos.short(self.u, self.spec)
        text = cosmos.short(self.u, self.spec, self.company.progress())
        first = self.company.standings()[0] if self.company.race else None
        if first and first[0] != self.company.me and self.spec["goal"] != "story":
            text += f"  ({self.company.name(first[0])}: {first[1]:,})".replace(",", " ")
        return text

    def lighter(self):
        changed, self.light = imgui.checkbox("Lighter picture (for a slower machine)", self.light)
        return changed

    def extras(self, f):
        self.lighter()

    def menu_extras(self):
        imgui.text_wrapped(cosmos.words(self.spec) + ". " + self._short())
        if self.lighter():
            self.helm.pic.detail = self.helm.pic.view.detail = 0.5 if self.light else 1.0

    def ending(self, f):
        spec, won, took = self.spec, self.ended == "won", cosmos.minutes(self.u)
        said = f"{max(1, round(took))} minute{'s' * (round(took) > 1)}"
        slain, first = self.ended == "slain", self.company.lost_to() if self.company is not None else ""
        title = spec["end"]["title"] if won and spec["end"]["title"] else \
            "That's that done" if won else "That's all" if slain else \
            f"{first} was there first" if first else "Out of time"
        self.centred(f, title + "###end", 420)
        if slain:
            imgui.text_wrapped(f"You fell aboard {self.helm.slain}, and nobody in there was going to carry you to a "
                               "harbour.")
        if won:
            stages.star_row(cosmos.stars(spec, took))
        got, n = cosmos.progress(self.u, spec) if self.company is None else self.company.progress()
        imgui.text_wrapped(f"{cosmos.words(spec)}: " + (f"done in {said}." if won else
                                                        f"{got:,} of {n:,}, and there it ends." if slain or first else
                                                        f"{got:,} of {n:,} when the {spec['limit']} minutes were up."))
        if won and cosmos.stars(spec, took) < 3:
            imgui.text_disabled(f"Three stars: within {cosmos.par(spec)} minutes.")
        if (won or first) and imgui.button("Stay, and go where you like", (-1, 40 * self.pad.scale)):
            self.ended, self.staying = None, True
            self.save()
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a space simulation project in a window of its own."""
    stages.play(Voyages, project, title)
