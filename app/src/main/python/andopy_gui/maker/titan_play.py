"""Aboard a titan, and at its controls: walk its decks (procibattle walkable/titan), ride the turbolift
between them, take the command chair on the bridge to pilot it, and get up again to walk the decks.

    from andopy_gui.maker import titan_play
    cmd = titan_play.Command(view, ui, titan="warden", seed=3)
    gl.run(view, cmd.frame)

Aboard, the decks are a maker project (aboard_project): one third-person level per deck, each with a start
in its lift lobby, the lift's controls in the car (a "lift" entity: USE picks the deck) and crew at their
posts; the bridge starts by the command chair, a "seat" entity. Taking the seat (F, or USE) hands over to the
pilot's view (Pilot): the titan on open ground, seen from behind (chase) or the pilot's own seat (V). W/S walk,
A/D turn, Space (or FIRE) fires at the walkers coming over the hills, M (or MISSILES) sends a salvo, X (or
STOMP) stamps on what's near, F (or STAND) gets up: back on the bridge, standing by the chair. Esc on the
decks opens a pause menu.
"""

from andopy_gui import awards, imgui, procgen, rumble, scene, touch
from andopy_gui.maker import project as proj
from andopy_gui.maker import runtime, titan, titan_view

TITANS = ["bastion", "paladin", "warden", "seraph", "ark", "drake"]
VIEWS = titan_view.VIEWS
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

PAD = {"rt": ("@fire", "Fire"), "a": ("@fire", ""), "x": ("@salvo", "Missiles"), "lt": ("@stomp", "Stomp"),
       "y": ("@view", "View"), "b": ("@stand", "Stand up"), "start": ("@stand", "")}   # a gamepad's buttons


class Levers:
    """The titan's controls: the stick and buttons on the touch layer, the keys and the gamepad, read into
    titan.Battle.step's arguments. add_stick and add_button put them on (a Stages game keeps its own)."""

    BUTTONS = (("fire", (0.8, 0.62, 1, 1), "FIRE"), ("salvo", (0.62, 0.80, 0.8, 1), "MISSILES"),
               ("stomp", (0.62, 0.60, 0.79, 0.79), "STOMP"), ("stand", (0.86, 0.42, 1, 0.6), "STAND"),
               ("view", (0.70, 0.42, 0.85, 0.59), "VIEW"))

    def __init__(self, add_stick, add_button):
        self.btn = {name: add_button(area, name) for name, area, _ in self.BUTTONS}  # (first: they win over the stick)
        self.stick = add_stick((0, 0.3, 0.45, 1), 70, "walk")
        self.pulled = False

    def read(self, keys, field=None, view=None):
        """field, view: from the bridge in a headset, its two sticks are in the pilot's own hands: the left one walks
        and turns it, the right trigger is its guns, the left one its missiles, and both first buttons stomp, or
        the right stick pressed in. The left one pressed in is the view."""
        sx, sy = self.stick.value
        out = {"ahead": keys.axis(("s", "down"), ("w", "up")) - sy,
                "turn": keys.axis(("a", "left"), ("d", "right")) + sx,
                "fire": keys.down("space", 1) or self.btn["fire"].held,
                "salvo": keys.tap("m", 3) or self.btn["salvo"].pressed,
                "stomp": keys.tap("x") or self.btn["stomp"].pressed}
        k = field.cab.mech_sticks(view, field.b.time) if field is not None and field.inside else None
        if k is not None:
            if k.walk is not None:
                out["ahead"], out["turn"] = k.walk, k.turn
            out["fire"] = out["fire"] or k.pulls[1]
            out["salvo"] = out["salvo"] or k.pulls[0] and not self.pulled
            out["stomp"] = out["stomp"] or k.both or k.middle
            if k.cool:
                field.next_view()
            self.pulled = k.pulls[0]
        return out

    def draw(self, hide=()):
        """The thumbs' buttons and stick, over everything (touch only)."""
        dl = imgui.get_foreground_draw_list()
        for name, _, label in self.BUTTONS:
            if name in hide:
                continue
            btn = self.btn[name]
            x0, y0, x1, y1 = btn.rect()
            c = ((x0 + x1) / 2, (y0 + y1) / 2)
            dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.42,
                                 imgui.color_u32(0.8, 0.8, 0.8, 0.45 if btn.held else 0.2))
            w, h = imgui.calc_text_size(label)
            dl.add_text((c[0] - w / 2, c[1] - h / 2), imgui.color_u32(1, 1, 1, 0.95), label)
        x0, y0, x1, y1 = self.stick.rect()
        cx, cy = self.stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)
        vx, vy = self.stick.value
        rad = self.stick.radius_px
        dl.add_circle((cx, cy), rad, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
        dl.add_circle_filled((cx + vx * rad, cy + vy * rad), rad * 0.35, imgui.color_u32(1, 1, 1, 0.3))


def _of(owner, name):
    """An attribute that is really owner's."""
    return property(lambda self: getattr(getattr(self, owner), name),
                    lambda self, v: setattr(getattr(self, owner), name, v))


class Pilot:
    """The titan on open ground, its pilot in the chair, with no end to the waves (a titan.Battle, shown by a
    titan_view.Field): walk it, turn it, fire, get up (see the module doc). Made a step at a time (build(), for
    procgen.Loader); frame(f) returns "stand" when the pilot gets up."""

    x, z, heading, foes, fire_t, hull = (_of("battle", n) for n in ("x", "z", "heading", "foes", "fire_t", "hull"))
    clip, view_k, fx, cam, eye = (_of("field", n) for n in ("clip", "view_k", "fx", "cam", "eye"))

    def __init__(self, cmd):
        self.cmd = cmd
        spec = dict(proj.DEFAULTS_TITAN_MISSION, titan=cmd.titan, seed=cmd.seed)
        self.battle = titan.Battle(spec, endless=True)
        self.field = titan_view.Field(self.battle, "day", seed=cmd.seed)
        self.pad = touch.layer(cmd.view)
        self.owners, self.levers = [], None
        self.msg, self.msg_t = "", 0.0

    @property
    def ready(self):
        return self.field.ready

    def build(self):
        return self.field.build()

    # -- the controls
    def enter(self):
        self.leave()

        def own(region):
            self.owners.append(region)
            return region
        self.levers = Levers(lambda area, radius, name: own(self.pad.stick(area, radius=radius, name=name)),
                             lambda area, name: own(self.pad.button(area, name=name)))
        self.say("You have the titan. F to stand up.")
        if not self.foes:
            self.battle.next_wave()

    def leave(self):
        for o in self.owners:
            self.pad.remove(o)
        self.owners = []

    def say(self, text, t=4.0):
        self.msg, self.msg_t = text, t

    def fire(self):
        """Fires the guns, if they're ready."""
        self.battle.fire()
        self.field.step(0.0)

    def step(self, dt):
        self.msg_t = max(0.0, self.msg_t - dt)
        self.battle.step(dt, **self.levers.read(self.cmd.keys, self.field, self.cmd.view))
        cups = self.cmd.cups
        for what, d in self.field.step(dt):
            if what == "wave":
                cups.best("wave", d["wave"])
                cups.best("waves", d["wave"])
                self.say(f"Wave {d['wave']}: {d['count']} inbound.")
            elif what == "kill":
                cups.unlock("kill")
                cups.add("kills")
            elif what == "clear" and d["unhurt"]:
                cups.unlock("clean")
            elif what == "overheat":
                self.say("The guns are too hot. Let them cool.")
            elif what == "down":
                self.say("The titan is down! The crew are getting it up.")
            elif what == "up":
                self.say("Back on its feet. Hull mended.")
                cups.unlock("rise")

    # -- drawing
    def hud(self, f):
        keys, b = self.cmd.keys, self.battle
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("titan", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        imgui.text(f"The {self.cmd.titan.capitalize()}   {VIEWS[self.view_k]} view")
        self.field.panel()
        imgui.text(f"Wave {b.wave}   down: {b.kills}")
        if not keys.touch:
            imgui.text("   ".join(f"{k}: {what.lower()}" for k, what in keys.pads.help()) if keys.pads.active
                       else "W/S walk  A/D turn  Space fire  M missiles\nX stomp  V view  F stand up")
        if self.msg_t > 0:
            imgui.text_wrapped(self.msg)
        imgui.end()
        self.field.radar(f)
        if keys.touch:
            self.levers.draw()

    def frame(self, f):
        """A frame at the controls: "stand" once the pilot gets up, else None."""
        keys = self.cmd.keys
        keys.pads.bind(PAD)
        keys.update(playing=False)             # (the mouse stays free)
        keys.pads.playing = True
        dt = min(f.dt, 0.05)
        self.step(dt)
        self.field.draw(f, dt, keys.axis(("q",), ("e",)))
        self.cmd.ui.new_frame(f)
        self.hud(f)
        self.cmd.ui.render()
        btn = self.levers.btn
        up = keys.tap("f", "escape") or btn["stand"].pressed
        if keys.tap("v") or btn["view"].pressed:
            self.field.next_view()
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
        if not self.pilot.ready:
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
