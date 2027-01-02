"""A space game to live in, on a view: fly by Newton, trade, fight, dock and get out, land and walk away over the hill.
The rules are procibattle's universe, skirmish and outland; the pictures cosmos_view's; the pages cosmos_menu's. The
Game Maker's space simulations play it (cosmos_play), and so can a game of your own.

    class Mine(cosmos_game.Voyage):
        def did(self, what, n=None): ...         # for achievements
        def save(self): ...                      # something worth saving has happened
        def leaving(self): ...                   # ImGui buttons on the options page: ways out

    v = Mine(view, ctl, tale=STORY)                          # STORY: as in cosmos_tale; ctl: a controls.Controls
    for part, words in v.lay_out(u, "pilot"): ...            # u: a universe.Universe (for procgen.Loader)
    v.arrive()
    v.frame_begin(dt)                                        # each frame: the game goes on, unless a page is open
    v.draw_world(f); v.hud(f); v.menu(f)                     # the last two in an ImGui frame

Modes: "race" (cosmos_race), "raid" (fighting aboard somebody else's ship: cosmos_storm),
"fly" (at the controls, also when docked or landed: parked is True then), "aboard" (walking about your ship as
it flies), "deck" (in a station or a building) and "foot" (on a planet).
"""
import math
import random
import time

import numpy as np

from andopy_gui import awards, controls, hud, imgui, posture, prizes, procgen, rumble, scene, talk, touch
from andopy_gui import wayback
from andopy_gui.maker import cosmos_giant, cosmos_mech, cosmos_menu, cosmos_storm, cosmos_tale, cosmos_view, planet_view
from andopy_gui.maker import cosmos_anchor, cosmos_arc, cosmos_base, cosmos_city, cosmos_cyber, cosmos_hollow
from andopy_gui.maker import cosmos_clans, cosmos_dig, cosmos_prometheus, cosmos_sea
from andopy_gui.maker import (cosmos_bag, cosmos_belt, cosmos_climb, cosmos_helm, cosmos_race, cosmos_radar, cosmos_rock,
                              cosmos_hideout, cosmos_reins, cosmos_stuff, cosmos_touch, cosmos_walk)
from andopy_gui.maker import cosmos_ears, cosmos_work, onarm, texel_screen
from andopy_gui.maker.cosmos_art import frame, matrix
from procibattle import deepspace as ds
from procibattle import outland as O
from procibattle import citycars, citylife, colossus, cybercity, cybernetics, genomeships, mechs, prototypes
from procibattle import perching, prometheus, skirmish, strongholds, voices
from procibattle.convoy import Told
from procibattle.hifi.geo import place
from procibattle.universe import GOODS

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
# the touch screen's buttons: where, and what each is called in flight, on foot and indoors
BUTTONS = {
    "menu": (0.91, 0.0, 1.0, 0.12), "a": (0.86, 0.72, 1.0, 1.0), "b": (0.73, 0.80, 0.86, 1.0),
    "c": (0.87, 0.48, 1.0, 0.70), "d": (0.74, 0.58, 0.87, 0.79), "e": (0.61, 0.83, 0.73, 1.0),
    "f": (0.49, 0.83, 0.61, 1.0), "g": (0.37, 0.83, 0.49, 1.0), "h": (0.90, 0.14, 1.0, 0.30),
    "i": (0.42, 0.62, 0.58, 0.80), "j": (0.90, 0.31, 1.0, 0.47), "k": (0.60, 0.65, 0.73, 0.81),
    "l": (0.74, 0.38, 0.87, 0.56), "m": (0.55, 0.0, 0.68, 0.23)
}
LOW, TOP = 0.09, (0.12, 0.10)                            # and how far in from the sides what's in corners is, of 1
                                                         # (a lens blurs what's far out): the low one; the top one, and
                                                         # how far down that is
LINE = 0.68                                              # in a headset: how far down what a key would do is, of 1
NAMES = {
    "fly": {
        "a": "FIRE", "b": "BEAM", "c": "UP", "d": "DOWN", "e": "DRIVE", "f": "TARGET", "g": "AUTO", "h": "VIEW",
        "i": "USE", "j": "ROCKET", "k": "DRONES", "l": "POWER", "m": "RADAR", "menu": "MENU"
    }, "foot": {
        "a": "FIRE", "b": "DIG", "c": "JUMP", "d": "RUN", "e": "SCAN", "f": "BUILD", "g": "GUN", "h": "VIEW",
        "i": "USE", "j": "CROUCH", "k": "SHIP", "menu": "MENU"
    }, "mech": {
        "a": "FIRE", "b": "SECOND", "c": "JETS", "d": "RUN", "e": "SCAN", "f": "BUILD", "g": "BLOW", "h": "VIEW",
        "i": "USE", "k": "SHIP", "menu": "MENU"
    }, "race": {"a": "GO", "b": "BRAKE", "c": "HOP", "d": "BOOST", "h": "VIEW", "menu": "MENU"},
    "deck": {"a": "HUNT", "c": "JUMP", "i": "USE", "h": "VIEW", "j": "CROUCH", "d": "RUN", "menu": "MENU"}, "raid": {
        "a": "FIRE", "b": "HEAL", "c": "JUMP", "d": "RUN", "g": "GUN", "h": "VIEW", "i": "USE", "j": "CROUCH",
        "menu": "MENU"
    }
}
PADS = {
    "fly": {
        "rt": ("@a", "Fire"), "lt": ("@b", "Mining beam"), "rb": ("g", "Missile"), "lb": ("shift_l", "Boost"),
        "a": ("@c", "Up"), "b": ("@d", "Down"), "x": ("f", "Dock or get out"), "y": ("j", "Stride drive"),
        "up": ("n", "Autopilot"), "down": ("h", "Scan"), "left": ("q", "Roll left"), "right": ("e", "Roll right"),
        "rs": ("t", "Target"), "ls": ("v", "View"), "select": ("o", "Orders"), "start": ("Escape", "Menu")
    }, "foot": {
        "rt": ("@a", "Fire"), "lt": ("@b", "Cut and dig"), "a": ("space", "Jump, jets"), "x": ("e", "Use"),
        "ls": ("shift_l", "Run"), "y": ("q", "Scan"), "b": ("b", "Build"), "rb": ("x", "Next gun"),
        "lb": ("r", "Turn a piece"), "up": ("v", "View"), "down": ("l", "Torch"), "select": ("tab", "Pack"),
        "left": ("t", "Your ship fires there"), "right": ("g", "Grenade"), "rs": ("z", "Crouch"),
        "start": ("Escape", "Menu")
    }, "mech": {
        "rt": ("@a", "Fire"), "lt": ("@b", "Shoulders"), "a": ("space", "Jets"), "x": ("e", "Climb out"),
        "ls": ("shift_l", "Run"), "y": ("q", "Scan"), "b": ("b", "What to build"), "rb": ("r", "Strike"),
        "lb": ("x", "Next to build"), "up": ("v", "View"), "down": ("l", "Lamps"), "select": ("tab", "Pages"),
        "left": ("t", "Your ship fires there"), "start": ("Escape", "Menu")
    }, "race": {
        "rt": ("@a", "Go"), "lt": ("@b", "Brake"), "a": ("space", "Hop"), "x": ("@d", "Boost"), "rb": ("@d", "Boost"),
        "ls": ("@d", ""), "rs": ("@d", ""), "up": ("v", "View"), "start": ("Escape", "Menu")
    }, "raid": {
        "rt": ("@a", "Fire"), "a": ("space", "Jump"), "x": ("e", "Use"), "ls": ("shift_l", "Run"),
        "rb": ("x", "Next gun"), "right": ("g", "Grenade"),
        "lb": ("h", "Medkit"), "up": ("v", "View"), "down": ("z", "Crouch"),
        "select": ("tab", "Pack"), "start": ("Escape", "Menu")
    }, "deck": {
        "a": ("space", "Jump"), "x": ("e", "Use"), "ls": ("shift_l", "Run"), "up": ("v", "View"),
        "down": ("z", "Crouch"), "select": ("tab", "Pages"), "start": ("Escape", "Menu")
    }, "suit": {
        "rt": ("@c", "Up"), "lt": ("@d", "Down"), "rb": ("@a", "Cut rock"), "a": ("space", "Kick off"),
        "x": ("f", "Go aboard, or call"),
        "ls": ("shift_l", "Faster"), "y": ("x", "Jets hold you"), "left": ("q", "Roll left"),
        "right": ("e", "Roll right"), "down": ("t", "Target"), "up": ("v", "View"), "select": ("tab", "Pages"),
        "b": ("b", "Build a base"), "start": ("Escape", "Menu")
    }, "build": {
        "lt": ("shift_l", "Fast"), "y": ("b", "Done building"), "rt": ("f1", "Do it"), "a": ("r", "Turn"),
        "b": ("z", "Undo"), "lb": ("q", "Down"), "rb": ("x", "Up"), "start": ("Escape", "Done building")
    }
}
HELP = {
    "fly": (("W S", "ahead, back"), ("A D", "aside"), ("R C", "up, down"), ("Mouse", "steer"), ("Q E", "roll"),
            ("J", "stride drive"), ("N", "autopilot"), ("F", "dock"), ("H", "scan"), ("B", "drones"), ("O", "orders"),
            ("Z", "aim for engines"), ("K K", "leave her")),
    "raid": (("W A S D", "walk"), ("Shift", "run"), ("Space", "jump"), ("Ctrl", "crouch"), ("Left button", "fire"),
             ("X", "next gun"), ("G", "grenade"), ("H", "medkit"), ("E", "use")),
    "pod": (("W A S D R C", "thrust"), ("Mouse", "steer"), ("N", "let it find the way"), ("F", "back aboard")),
    "foot": (("W A S D", "walk"), ("Space", "jump, jets"), ("Right button", "cut, dig"), ("G", "grenade"),
             ("Q", "scan"), ("Ctrl", "crouch"),
             ("E", "use"), ("B", "build"), ("T", "your ship fires"), ("Tab", "pack")),
    "mech": (("W A S D", "walk"), ("Space", "jets"), ("Left button", "arms"), ("Right button", "shoulders"),
             ("Right button", "great beam"), ("Right button", "arm cannon"), ("R", "strike"), ("B", "build"),
             ("T", "your ship fires"), ("E", "climb out"), ("Tab", "pages")),
    "car": (("W A S D", "drive"), ("Shift", "faster"), ("Space", "up, and away"), ("Left button", "laser"),
            ("E", "climb out"), ("V", "view"), ("Tab", "pages")),
    "wheels": (("W A S D", "drive"), ("Shift", "faster"), ("Space", "brake"), ("E", "get out"), ("V", "view"),
               ("Tab", "map")),
    "hover": (("W A S D", "drive"), ("Shift", "faster"), ("Space", "climb"), ("E", "get out"), ("V", "view"),
              ("Tab", "map")),
    "deck": (("W A S D", "walk"), ("Space", "jump"), ("Ctrl", "crouch"), ("E", "use"), ("Tab", "pages")),
    "race": (("W S", "go, brake"), ("Mouse or A D", "steer"), ("R C", "up, down"), ("Shift", "boost"),
             ("Space", "hop"), ("Space", "handbrake"), ("V", "view")),
    "gun": (("Mouse", "aim"), ("Left button", "fire"), ("Y", "get up")),
    "suit": (("W A S D R C", "jets"), ("Shift", "faster"), ("Mouse", "look"), ("Q E", "roll"),
             ("Space", "kick off"), ("LMB", "cut rock"), ("X", "jets hold you"),
             ("F", "go aboard, or call for help"), ("B", "build a base"), ("V", "view")),
    "base": (("W A S D", "walk"), ("Shift", "run"), ("Mouse", "look"), ("Space", "jump"), ("J", "crouch"),
             ("F", "doors, and what there is to use"), ("B", "build"), ("V", "view"))
}
WHITE, DIM, GOLD, RED, BLUE = (238, 244, 248), (160, 182, 196), (255, 214, 120), (255, 110, 84), (130, 200, 255)
GREEN = (140, 240, 170)
BUILD = list(O.PIECES)


def credits(n):
    return f"{n:,.0f}".replace(",", " ")


def far_words(m):
    if m < 1000:
        return f"{m:.0f} m"
    if m < 1.0e6:
        return f"{m / 1000:.1f} km" if m < 1.0e5 else f"{m / 1000:.0f} km"
    return f"{m / 1.0e6:.1f} Mm" if m < 1.0e9 else f"{m / 1.0e9:.2f} Gm"


class Voyage(cosmos_storm.Storm, cosmos_mech.Drivers, cosmos_giant.Strider, cosmos_work.Toil, cosmos_base.Footing,
             cosmos_sea.Harbour, cosmos_radar.Scope, cosmos_arc.Warden, cosmos_anchor.Mooring, cosmos_city.Citizen, cosmos_cyber.Chrome,
             cosmos_hollow.Worldly, cosmos_prometheus.Captain, cosmos_clans.Outlaws,
             cosmos_dig.Digger,
             cosmos_race.Starter, cosmos_menu.Pages, cosmos_ears.Ears):
    """See the module doc. goal: what's to be done, for a corner of the screen."""
    goal = ""
    facing = 0  # who you talk to on foot (an outland.Mob's id)
    takes_afar = 4.0  # metres: how far off a player in a headset may choose to take loose things (andopy_gui.afar)
    takes_hold = True  # and whether they may choose to touch people and creatures, and hold them (andopy_gui.handson)
    mates = None  # a maker/cosmos_company.Company, while friends are in it too
    wrist_menu = ""  # a menu on the player's arm in a headset, and on Backspace (andopy_gui.wristmenu has how it's written)
    wrist_does, wrist_fills = {}, {}  # (what its buttons do and what fills it, besides maker/onarm.py's own)

    def __init__(self, view, ctl, tale=None, detail=1.0, own=None, picture=None):
        self.gl, self.ctl, own = view, ctl, own or (lambda region: region)
        pad = touch.layer(view)
        self.btn = {n: own(pad.button(area, name=n)) for n, area in BUTTONS.items()}
        self.stick = own(pad.stick((0.0, 0.38, 0.36, 1.0)))
        self.look = own(pad.drag((0.0, 0.0, 1.0, 1.0)))
        self.tale = cosmos_tale.Tale(tale)
        self.pic = picture or cosmos_view.Picture(detail)
        self.radio = talk.Radio(gap=5.0)
        self.speak, self.steady = True, 1.0
        self.texels, self.lined = 0, True  # (drawn in texels, so many a side; with outlines)
        self.u = self.sc = self.land = self.deck = self.house = None
        self.state = "title"
        self.helm = cosmos_helm.Helm(self)  # (what hands take hold of, in a headset)
        self.reins = cosmos_reins.Reins(self)  # (what drives on the ground, or races)
        self.stuff = cosmos_stuff.Stuff(self)  # (and what they pick up)
        self.climb = cosmos_climb.Climbs(self)  # (and what they climb)
        self.walk = cosmos_walk.Walk(self)  # (and, outside in a suit, what they pull you along)
        self.hide = cosmos_hideout.Hideout(self)  # (your bases on them)
        self.stones = cosmos_rock.Stones(self)  # (and the rocks out there, and what cuts them)
        self.bag = cosmos_bag.Bag(self)  # (and what you've brought from the hub)
        self.kit = cosmos_belt.Kit(self)  # (and what you wear)
        self.reach = cosmos_touch.Reach(self)  # (and whom they touch)
        self.arm = onarm.SpaceArm(self)  # (and what's on your arm)
        self.tune, self.loops, self.barks = None, {}, {}
        self.clear()

    def clear(self):
        """As a game starts."""
        self.mode, self.view, self.parked = "fly", "chase", False
        self.aim, self.free, self.stride, self.running, self.torch = [0.0, 0.0], [0.0, 0.0], False, False, True
        self.course, self.asked_out, self.building, self.turned = None, 0.0, None, 0
        self.t, self.msg, self.msg_t, self.news, self.fade, self.black = 0.0, "", 0.0, [], 1.0, 0.0
        self.hits, self.hit, self.kill, self.beam, self.bob, self.kick = set(), 0.0, False, None, 0.0, 0.0
        self.talking, self.line, self.page, self.tab, self.near = None, None, None, None, None
        self.wing, self.sure = None, 0.0
        self.asset, self.seat, self.trip = None, None, None
        self._calm()
        self.slow, self.saved, self.steps, self.acts, self.shake = 0.0, 0.0, 0.0, {}, 0.0
        self.way, self.way_deck = wayback.Way(self.gl), None  # the portal to the hub, and the hangar it stands in
        self.eye_at, self.lag, self.wait, self.reading, self.then = ZERO, None, "", None, None
        self.grounds, self.lines, self.heard, self.bound = {}, [], 0, ""

    # ------------------------------------------------------------------ what a game says
    def did(self, what, n=None):
        """Something's been done, for achievements."""

    def save(self):
        """Something worth saving has happened."""

    def leaving(self):
        """ImGui buttons on the options page: ways out."""

    # ------------------------------------------------------------------ starting
    def lay_out(self, u, start=None):
        """Makes what there must be to begin with. start: how, for a new game."""
        self.clear()
        self.u = u
        if u.you.more.get("look") and not self.chose:
            self.texels, self.lined = u.you.more["look"]
        self.looks_so(self.texels, self.lined)
        yield 0.02, "The stars"
        kept = u.you.more.get("game", {})
        if start == "settler":
            self._settle()
        self.sc = skirmish.Scene(u)
        u.ask = lambda die, live: prizes.death(die, live, u.shared is not None)
        self.sc.ground, self.sc.solid = self._ground, self._solid
        self.pic.arrive(self.sc)
        if u.you.place or kept.get("landed"):
            yield 0.05, "The harbour" if u.you.place and u.places[u.you.place].dock else "The ground"
            self._park()
        mode = "foot" if start == "settler" else kept.get("mode", "fly")
        orbit = u.you.more.get("orbit")
        if mode == "foot" and orbit and orbit[0] == u.you.system and not self.sc.ship.landed and kept.get("way"):
            self._land_on(orbit[1], tuple(kept["way"])).walls = self._hull_wall
            self.mode, self.view, self.sc.auto, self.sc.away = "foot", "eyes", ("hold", None), True
        elif orbit:
            u.you.more.pop("orbit")
        if mode == "foot" and (self.sc.ship.landed or orbit):
            if not self.mode == "foot":
                self._out()
            if kept.get("way"):
                self.land.go_to(tuple(kept["way"]))
        self.eye()
        while True:
            k = self.pic.store.need(self.pic.wanted(self))
            if self.land is not None:
                pv = self.pic.ground(self.sc, self.land.body, self.land.ground)
                E, ahead, top, fov = self.eye()
                pv.follow(planet_view.Look(scene.Camera(ZERO, ahead, top, fov), _Frame(), self.eye_at))
                k = 0.8 * k + 0.2 * pv.ready
            if k > 0.985:
                break
            time.sleep(0.02)  # (they're made by others: let them)
            yield 0.12 + 0.86 * k, "Ships, stations and worlds"
        if start:
            self.tale.begin(self, start)
        yield 1.0, "Ready"

    def _settle(self):
        """A settler begins in a town, on a world with air, the ship on its pad."""
        u = self.u
        towns = [p for p in u.spots() if p.kind == "town"]
        good = ("terran", "jungle", "ocean", "desert", "tundra", "city")
        p = next((p for k in good for p in towns if u.system.bodies[p.body]["kind"] == k), towns[0] if towns else None)
        if p is not None:
            u.you.place, u.ship.place, u.ship.system = p.id, p.id, u.you.system
            p.known = True

    chose = False  # (whether how it looks was picked here, rather than when the game was saved)

    def looks_so(self, texels, lined=True):
        """Draws it as 3D pixel art, with so many texels along a side (maker.texel_screen.SIZES); 0: as things are."""
        self.texels, self.lined = texels, lined
        self.pic.texel(texels, lined)
        if self.u is not None:
            self.u.you.more["look"] = [texels, lined]

    def arrive(self):
        """The loading's over."""
        self.state, self.fade = "play", 1.0
        self.look.take()
        self.stop_sounds()
        self.start_sounds()
        self.pic.store.tidy()

    def start_sounds(self):
        self.tune = procgen.Music("exploration", self.u.seed % 7 + 1, volume=0.10)
        self.loops = {
            k: procgen.play(n, 0.0, p, loop=True) for k, (n, p) in {
                "engine": ("engine_jet",
                           0.45), "wind": ("amb_wind",
                                           0.9), "rain": ("amb_rain",
                                                          1.0), "hum": ("amb_mine",
                                                                        0.55), "crowd": ("amb_crowd",
                                                                                         0.9), "night": ("amb_night",
                                                                                                         1.0)
            }.items()
        }

    def stop_sounds(self):
        self.radio.stop()
        self.hush()
        rumble.stop()
        for s in (self.tune, *self.loops.values()):
            if s is not None:
                s.stop()
        self.tune, self.loops = None, {}

    # ------------------------------------------------------------------ words
    def say(self, text, seconds=2.8):
        self.msg, self.msg_t = text, seconds

    def note(self, text, good=True):
        self.news = [q for q in self.news if q[0] != text][-5:] + [[text, 6.0, good]]

    def said(self, who, text, seconds=None):
        """Somebody says something: it's written, and spoken in a voice of theirs."""
        if not text:
            return
        self.lines.append((who, text))
        del self.lines[:-60]
        self.line = [who, text, seconds or 2.5 + len(text) * 0.055]
        if self.speak and who:
            v = self.tale.data.get("voices", {}).get(who)
            kind, seed = v or (("man", "woman", "elder")[sum(map(ord, who)) % 3], sum(map(ord, who)) % 40)
            at = self.mouth(who) if self.ear() is not None else None
            b = self.barks.get((who, at is None))
            if b is None:
                b = self.barks[who, at is None] = voices.Barks(voices.voice(kind, seed), voices.Language(seed % 7), {},
                                                               at is None)
            b.lines["now"] = [text]
            b._last.pop("now", None)
            self.radio.mode = "speak"
            self.radio.say(b, "now", who, answer=True,
                           spot={"at": at, "camera": self.ear(), "reach": 40.0} if at is not None else None)

    def tale_said(self, who, text, stage):
        """A stage of the story begins."""
        self.say(stage["title"], 4.5)
        self.said(who, text)
        self.sound("discovery", 0.4)
        gift = stage.get("gift") or {}
        self.u.you.money += gift.get("money", 0)
        for item, n in gift.get("items", {}).items():
            O.give(self.u, item, n)
        self.did("stage", self.tale.state(self.u)["at"])
        if self.mode == "foot":
            self._pin()

    def tale_over(self, end):
        self.u.you.money += end.get("money", 0)
        if end.get("text"):
            self.reading = [end.get("title") or "The end", end["text"], None]
            self.state = "read"
        self.said(end.get("who", ""), end.get("say", ""))
        self.sound("quest_complete", 0.6)
        self.did("tale")

    # ------------------------------------------------------------------ the ground, for the rules
    def land_body(self, at):
        b, _, _ = self.sc.space.near(at)
        return self.sc.space.bodies.index(b) - 1 if b is not None else -1

    def _land_on(self, body, at=None):
        """The Outland of a body of this system (made as you come near it, or get out)."""
        if self.land is None or self.land.body != body or self.land.system != self.u.you.system:
            key = self.u.you.system, body
            if key not in self.grounds:
                self.grounds = {key: O.make_ground(self.u, *key)}
            self.land = O.Outland(self.u, body, at, self.grounds[key])
            self.land.walls = None
            pv = self.pic.lands.pop(body, None)
            if pv is not None:
                pv.close()
            self.pic.ground(self.sc, body, self.land.ground)
            self.sc._spin()
        return self.land

    def _ground(self, body, way):
        """(height, normal, the sea's height or None) under a ship. (What's molten can't be gone into.)"""
        i = self.sc.space.bodies.index(body) - 1
        if self.land is None or self.land.body != i:
            return -1e9, way, None
        way = tuple(map(float, way))
        high, sea = self.land.high(way), 0.0 if self.land.sea else None
        if sea is not None and self.land.ground.liquid == "lava":
            high, sea = max(high, 0.0), None
        return high, self.land.slope(way, 3.0), sea

    def _solid(self, p, q):
        if cosmos_anchor.ours(p):
            return cosmos_anchor.solid(p, q)
        m = self.pic.store.station(p.kind, p.looks, p.seed, 1.0)
        if cosmos_arc.ours(p):
            return cosmos_arc.solid(p, m.made if m is not None else None, q)
        return m is not None and bool(m.made.holds(np.array([q], float), 2.0)[0])

    def under(self):
        """The height of what's under your ship: the ground, or the sea she's over."""
        s = self.sc.ship
        if s.body is None or self.land is None or self.land.body != self.sc.space.bodies.index(s.body) - 1:
            return 0.0
        high = self.land.high(s.body.inside(s.n))
        return max(high, 0.0) if self.land.sea and s.height > -0.5 else high

    def _stands(self, land, way):
        """The height of what your parked ship stands on: the ground, or the sea if she's afloat."""
        high = land.high(way)
        return max(high, 0.0) if land.sea and not self.u.you.more.get("ship_deep") else high

    def sea_over(self):
        """How deep the water is where your ship's parked (metres)."""
        kept = self.u.you.more.get("ship_way")
        if not kept or self.land is None or not self.u.you.more.get("ship_deep"):
            return 0.0
        return max(0.0, -float(self.land.high(tuple(kept[2:]))))

    def _clear_eye(self, at, E, up):
        """A camera's place about your ship (at: hers): out of the ground, and on her side of the water."""
        s, b = self.sc.ship, self.sc.ship.body
        if b is None or self.land is None or self.land.body != self.sc.space.bodies.index(b) - 1:
            return E
        sea = self.land.sea and s.height > -0.5

        def low(e):
            """(the way up there, how much too low it is)."""
            n, h = b.up(self.sc.space.move(at, e))
            high = self.land.high(b.inside(n))
            return n, max(high + 1.5, 1.3 if sea else -1e9) - h

        n, short = low(E)
        if short > 0:  # nearer to her, if that's out of it, and over what's left
            best = E, n, short
            for t in (0.85, 0.7, 0.55, 0.42, 0.32):
                e = mul(E, t)
                n, short = low(e)
                if short < best[2]:
                    best = e, n, short
                if short <= 0.5:
                    break
            E = add(best[0], best[1], max(0.0, best[2]))
        if self.land.sea and not sea:  # she's under water, and so is it
            n, h = b.up(self.sc.space.move(at, E))
            if h > -0.7 and self.land.high(b.inside(n)) < -2.5:
                E = add(E, n, -0.7 - h)
        return E

    def hull_of(self, c=None):
        c = c or self.u.ship
        m = self.pic.store.ship(c.kind, c.style, c.paint, 1.0)
        return m.made if m is not None else None

    def _body_of(self):
        c = self.u.ship
        m = self.pic.store.ship(c.kind, c.style, c.paint, 1.0)
        return m.things.get("body") if m is not None else None

    def _tall(self):
        made, s = self.hull_of(), self.sc.ship
        if colossus.stands(s.kind):  # (on its feet, and its hull may never be asked for)
            s.tall = s.spec["long"] * 0.5
        elif made is not None and made.foot:
            s.tall = -float(made.foot) + 0.02
        if hasattr(s, "tall"):
            if not hasattr(s, "girth") and (body := self._body_of()) is not None:
                s.girth = float(abs(body.middle[0]) + body.half[0]), float(body.middle[1] + body.half[1])
            return s.tall
        s.guess = s.spec["long"] * 0.13 + 0.8  # (till her hull's been made: see _settles)
        return s.guess

    def _settles(self):
        """She was stood where she is before anybody knew how long her legs are: now they do."""
        s = self.sc.ship
        was = getattr(s, "guess", None)
        if was is None or not getattr(self.hull_of(), "foot", None):
            return
        s.guess, p = None, self.u.places.get(self.u.you.place)
        if self.parked and p is not None and p.dock and s.spec["size"] in "SM" or s.landed:
            s.at = self.sc.space.move(s.at, mul(s.top, self._tall() - was))
            s.sense()
            if s.landed:
                self.u.you.at = s.at

    # ------------------------------------------------------------------ parked, and getting about
    def _pad(self, land, p):
        """Where a town has you land: the way of a pad, from its planet's middle."""
        pads = [b for b in land.layout(p).places if b.kind.startswith("pad")]
        long = self.sc.ship.spec["long"]
        city = citylife.reach(p) if cybercity.is_one(p) else 0.0
        if strongholds.is_one(p) and p.built >= 1.0:  # (whichever of its pads is free, and fits)
            b = land.free_berth(p, self.sc.ship.spec["size"])
            if b is not None:
                return land.put_flat(p.way, *b.at)
            pads = []
        if long > (74 if city else 120) or strongholds.is_one(p):  # (beside it, on the most level ground there is)
            best = None
            for i in range(36):
                a, r = i * 2.4, long * 0.55 + 130.0 + 70.0 * p.size + 14.0 * i + 70 * strongholds.is_one(p)
                r = long * 0.6 + city + 14.0 * i if city else r
                way = land.put_flat(p.way, math.cos(a) * r, math.sin(a) * r)
                k = [land.high(land.put_flat(way, x * long * 0.4, y * long * 0.4)) for x, y in (
                    (0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]
                bad = max(k) - min(k) + (500.0 if land.sea and min(k) < 0 else 0.0) + r * 0.02
                if not self._roof(land, p, way) and (best is None or bad < best[0]):
                    best = bad, way
            if best is not None:
                return best[1]
        small = [b for b in pads if b.r * 1.7 >= long] or pads
        if not small:
            return land.put_flat(p.way, 0.0, 30.0 + 40.0 * p.size)
        b = small[(p.seed + (self.mates.me if self.mates is not None else 0)) % len(small)]
        return land.put_flat(p.way, *b.at)

    def _roof(self, land, p, way):
        """Whether a town's building is where your ship would stand."""
        r = self.sc.ship.spec["long"] * 0.3
        if cybercity.is_one(p):
            w = citylife.Here(p, land.R)
            return not w.c.free(*w.xz(way), max(4.0, r))
        return any(
            math.dist(way, land.put_flat(p.way, *b.at)) * land.R < b.r * 0.6 + r for b in land.layout(p).places
            if not b.kind.startswith("pad"))

    def _park(self, down=False):
        """Your ship is put where it stands: a hangar, the end of an arm, a town's pad, or the open ground. down: it's
        come down by itself, and stays there if it isn't on somebody's roof."""
        u, sc, s = self.u, self.sc, self.sc.ship
        p = u.places.get(u.you.place)
        self.stride = False
        if p is not None and p.dock:
            q, shape = sc.turned(p), sc.shape_of(p)
            if cosmos_anchor.ours(p):
                s.at = sc.spot(p, sc.quay(p, self.mates.me if self.mates is not None else 0))
            elif s.spec["size"] in "SM":
                x, y, z, _ = shape["pads"][self._berth(p)]
                s.at = sc.spot(p, (x, y + self._tall(), z))
            else:
                side, on = self._quay(self.mates.me if self.mates is not None else 0)
                s.at = sc.spot(p, (side * (shape["arms"] + s.spec["long"] * (0.3 + on) + 60.0), 0.0,
                                   shape["mouth"] * 0.4))
            s.q, s.vel, s.spin = q, ZERO, ZERO
            s.sense()
        else:
            if p is not None:
                body, way = p.body, None
            else:
                kept = u.you.more.get("ship_way")
                body = kept[1] if kept and kept[0] == u.you.system else self.land_body(s.at)
                way = tuple(kept[2:]) if kept and kept[0] == u.you.system else s.body.inside(s.n)
            land = self._land_on(body, p or way)
            here = tuple(map(float, s.body.inside(s.n))) if down else None
            if here and (p is None or not self._roof(land, p, here)):
                way = here
            if way is None:
                way = self._pad(land, p)
            b = sc.space.bodies[body + 1]
            up = b.outside(way)
            if down:  # (come down on the bottom of the sea, or in the shallows)
                u.you.more["ship_deep"] = bool(land.sea and land.high(way) < 0.0 and s.sea is not None)
            elif p is not None:
                u.you.more.pop("ship_deep", None)
            s.at = b.above(up, self._stands(land, way) + self._tall())
            s.vel, s.spin, s.stride = ZERO, ZERO, 0.0
            s.sense()
            s.q = ds.facing(unit(sub(s.ahead, mul(up, dot(s.ahead, up))), cross(up, (0.3, 1.0, 0.2))), up)
            s.landed, u.you.at = True, s.at
            if p is None:
                sc.landed = b.name
            u.you.more["ship_way"] = [u.you.system, body, *map(float, way)]
        self.parked, self.aim, self.free = True, [0.0, 0.0], [0.0, 0.0]

    def _berth(self, p, seat=None):
        """Which of a hangar's pads your ship stands on (or a friend's)."""
        seat = seat if seat is not None else self.mates.me if self.mates is not None else 0
        return seat % len(skirmish.SHAPES[p.kind]["pads"])

    def _quay(self, seat):
        """Which arm a ship that's too big for the hangar lies at, and how far along: (1 or -1, 0, 1...)."""
        return (1, -1)[seat % 2], seat // 2

    def _leave(self):
        """Off: out of the hangar, or up. (The dock, or your ship herself, sees to the first of it.)"""
        u, sc, s = self.u, self.sc, self.sc.ship
        self.parked, self.mode, self.deck, self.house, self.talking = False, "fly", None, None, None
        ground = s.landed
        u.you.more.pop("ship_way", None)
        u.you.more.pop("ship_deep", None)
        led = sc.docked and u.you.place in u.places and u.places[u.you.place].dock
        if sc.docked:
            sc.berth = self.mates.me if self.mates is not None else 0
            sc.leave(led=True)                           # (the dock lifts her, and sends her out)
        if ground and sc.lift_off():                     # (she winds up, and rises: see liftoff)
            led = True
            self.did("off")
        elif ground:
            s.landed = False
            s.at = add(s.at, s.n, 1.5)
            s.vel = add(s.vel, s.n, 7.0)
            s.sense()
            self.did("off")
        sc.landed = ""
        self.sound("engine_jet", 0.4, 0.8)
        if not led:
            self.say(f"The {u.ship.name} is away", 2.0)
        u.note("leave")
        self.aim, self.lag = [0.0, 0.0], None

    def _dim(self, then, words=""):
        """The picture goes dark, something's done, and it comes back."""
        if self.then is None:
            self.then, self.wait = then, words

    def _out(self):
        """Out of your ship: into the hangar, or onto the ground."""
        u, sc = self.u, self.sc
        p = u.places.get(u.you.place)
        self.view = "eyes" if self.view in ("cockpit", "eyes") else self.view
        if p is not None and p.dock:
            m = self._station_model(p)
            if m is None:
                return False
            at = None
            if cosmos_anchor.ours(p):
                at = self._gate(p)
            elif sc.ship.spec["size"] in "SM":
                x, _, z, _ = skirmish.SHAPES[p.kind]["pads"][self._berth(p)]
                back = np.linalg.inv(m.made.frame)
                side = 1 if x < 0 else -1
                for off in (0.36, 0.5, 0.62, 0.8):
                    q = (back @ np.array([x + side * (sc.ship.spec["long"] * off + 2.5), 0.0, z, 1.0]))
                    if m.interior.floor(q[0], q[2], 0.4) is not None:
                        at = float(q[0]), float(q[2])
                        break
            yaw = math.copysign(math.pi / 2, -at[0]) if cosmos_anchor.ours(p) else math.pi
            self.deck = O.Deck(m.interior, p.owner, p.seed + int(u.time // 900), at=at, yaw=yaw)
            self.mode, self.house = "deck", None
            if not self.arc_level:
                self._way_back()
        else:
            kept = u.you.more.get("ship_way")
            way = tuple(kept[2:])
            land = self._land_on(kept[1], way)
            land.walls = self._hull_wall
            long = sc.ship.spec["long"]
            if long > 120:  # (from under her side, not a walk from her bows)
                b = sc.space.bodies[kept[1] + 1]
                land.go_to(unit(add(mul(way, land.R), b.inside(sc.ship.right), -(long * 0.13 + 12.0))))
            else:
                land.go_to(land.put_flat(way, long * 0.55 + 3.0, 0.0))
            land.vel, land.pitch = ZERO, 0.0
            land.ahead = land._flat(sub(land.p, mul(way, size(land.p))))
            self.mode, self.deck, self.house = "foot", None, None
            u.note("walk")
            self._pin()
        self.near = None
        return True

    def _way_back(self):
        """The portal to the hub, if this was opened from there: by where you step out into a station's hangar."""
        d = self.way_deck = self.deck

        def floor(p):
            at = float(p[0]), float(p[2])
            return None if self._in_ship(at) else d.inn.floor(*at, 0.3)

        self.way.at((d.at[0], d.y, d.at[1]), (math.sin(d.yaw), 0.0, math.cos(d.yaw)), floor)

    def _hull_wall(self, p, r):
        """Whether your own parked ship is in the way, on foot."""
        kept, L = self.u.you.more.get("ship_way"), self.land
        if not kept or kept[1] != L.body or L.mech is not None and L.mech.get("craft"):
            return False
        d = tuple(kept[2:])
        v = sub(p, mul(d, size(p)))
        if size(v) > self.sc.ship.spec["long"]:
            return False
        q = ds.qback(self.sc.ship.q, L_out(self, v))
        long = self.sc.ship.spec["long"]
        return (q[0] / (long * 0.13 + r))**2 + (q[2] / (long * 0.42 + r))**2 < 1.0

    def _board(self):
        """Back in your seat."""
        self.mode, self.deck, self.house, self.near, self.parked = "fly", None, None, None, True
        self.view = "cockpit" if self.view == "eyes" else self.view
        self.free, self.talking = [0.0, 0.0], None

    def _station_model(self, p):
        if cosmos_anchor.ours(p):
            return self._anchor_halls(p)
        if cosmos_arc.ours(p):  # (the deck you're on, as it is now)
            self.arc_level = self.arc_level if self.mode == "deck" else 0
            return self._arc_floor(p, self.arc_level)
        m = self.pic.store.models.get(("station", p.kind, p.looks, p.seed % 3, 1.0))
        if m is None:
            self.pic.store.ask(("station", p.kind, p.looks, p.seed % 3, 1.0), 0.0)
        return m

    def _indoors(self, thing):
        """Through a building's door."""
        p = self.u.places[thing.more["town"]]
        i = thing.more["index"]
        if cybercity.is_one(p):
            up = 12 if thing.more.get("roof") else 0
            return self._city_in(p, i, up, bool(up))
        b = self.land.layout(p).places[i]
        m = self.pic.store.house(b.kind, p.looks, b.seed)
        if m is None or m.interior is None:
            return
        self.house, self.mode = (p, i), "deck"
        out = next((r for r in m.interior.rooms if r.name == "out"), None)
        at = None
        if out is not None:  # just inside the door
            for z in (0.8, 1.4, 2.0, 2.8):
                q = (out.x0 + out.x1) / 2, out.z0 - z
                if m.interior.floor(*q, 0.35) is not None:
                    at = q
                    break
        self.deck = O.Deck(m.interior, p.owner, b.seed, 0.8, at=at, yaw=math.pi)
        self.near = None
        self.sound("lever", 0.4)

    def _outdoors(self):
        p, i = self.house
        if self.door is not None:
            return self._city_out()
        b = self.land.layout(p).places[i]
        a, off = math.radians(b.yaw), b.r * 0.72 + 2.6
        L = self.land
        L.go_to(L.put_flat(p.way, b.at[0] + math.sin(a) * off, b.at[1] + math.cos(a) * off))
        L.ahead = L._flat(sub(L.p, mul(L.put_flat(p.way, *b.at), size(L.p))))
        L.pitch, self.mode, self.deck, self.house, self.near = 0.0, "foot", None, None, None
        self.sound("lever", 0.4, 0.9)

    def _aboard(self):
        """Up from the seat, to walk about the ship."""
        c = self.u.ship
        m = self.pic.store.get(("aboard", c.kind, c.style), 0.0)
        if m is None:
            self.wait = "One moment"
            return
        helm = next((s for s in m.interior.spots if getattr(s, "what", "") == "helm"), None)
        self.deck = O.Deck(m.interior, "league", c.id, 0.0, at=(0.0, helm.at[-1] + 1.4) if helm else None, yaw=0.0,
                           crew=c.crew)
        self.view = "eyes"  # (there's no room behind you in most)
        self.mode, self.near = "aboard", None

    weightless = False                                   # whether your ship's gravity has been put off

    @property
    def adrift(self):
        """Whether nothing weighs anything where you are: in your own ship, out in space, from your own eyes."""
        return self.weightless and self.mode == "aboard" and self.view == "eyes" and self.seat is None and \
            not self.parked and self.sc is not None and not self.sc.docked and not self.sc.ship.landed

    # ------------------------------------------------------------------ where things are, for the picture
    def looks(self):
        if self.mode == "foot" and self.land is not None and self.land.armoured:
            return self._remade(dict(self.u.you.looks, role="armour"))
        if self.mode == "fly" and self.sc is not None and self.sc.suited:
            return self._remade(dict(self.u.you.looks, role="suit"))
        return self._remade(self.u.you.looks)

    def in_hand(self):
        if not self.kit.armed and not self.building and not self.acts.get("dig") and self.mode in ("foot", "raid"):
            return self.kit.has
        if self.mode == "raid":
            return "pistol" if O.foot(self.u)["gun"] == "pistol" else "rifle"
        if self.building:
            return "pad"
        if self.land is None:
            return ""
        return "cutter" if self.acts.get("dig") else {
            "pistol": "pistol", "rifle": "rifle", "scatter": "rifle", "lance": "rifle"
        }.get(self.land.f["gun"], "rifle")

    def clip(self):
        L = self.land
        if self.acts.get("dig"):
            return "dig"
        if (self.acts.get("fire") or self.bag.busy) and L.speed < 0.4:
            return "aim"
        return L.clip

    def deck_model(self, store):
        """(the Model of the rooms you're in, their matrix), for the picture."""
        u, E = self.u, self.pic.E
        if self.mode == "raid":
            m = self.storm_model()
            if m is None:
                return None
            F, q, base = self.storm_frame()
            return m, matrix(q, sub(base, E)) @ F
        if self.mode == "aboard" or self.mode == "fly":
            c = u.ship
            if self.mode == "fly" and not cosmos_view.in_a_room(c):
                return None  # (under its own glass)
            m = store.get(("aboard", c.kind, c.style), 0.5)
            return (m, matrix(self.sc.ship.q, mul(E, -1.0)) @ m.interior.frame) if m is not None else None
        if self.door is not None:
            m = self._city_model()
            return (m, self.pic._seen(self._door_frame())) if m is not None and self.pic.on is not None else None
        if self.house:
            p, i = self.house
            b = self.land.layout(p).places[i]
            m = store.house(b.kind, p.looks, b.seed)
            if m is None or self.pic.on is None:
                return None
            return m, self.pic.plot(tuple(p.way)) @ place((b.at[0], 0.0, b.at[1]), yaw=b.yaw) @ m.made.frame
        p = u.places[u.you.place]
        m = self._station_model(p)
        return (m, self.pic.station_matrix(self.sc, p) @ m.made.frame) if m is not None else None

    def ship_matrix(self, E):
        """Your ship's, seen from E; None where it isn't to be seen."""
        kept, L = self.u.you.more.get("ship_way"), self.land
        if self.sc.ship.landed and kept and L is not None and self.pic.on is not None and L.body == kept[1]:
            way = tuple(kept[2:])
            b = self.sc.space.bodies[L.body + 1]
            p = mul(way, L.R + self._stands(L, way) + self._tall())
            T, eye, scale = self.pic.on
            z = T[:3, :3].T @ np.array(self.sc.ship.ahead)
            y = np.array(b.inside(self.sc.ship.top))
            M = frame(np.cross(y, z), y, z)
            M[:3, :3] = T[:3, :3] @ M[:3, :3]
            M[:3, 3] = T[:3, :3] @ (np.asarray(p) - eye) * scale
            return M
        return matrix(self.sc.ship.q, mul(E, -1.0))

    def _on_foot_eye(self, eye, ahead, up):
        """From the planet's own axes to the picture's."""
        b = self.sc.space.bodies[self.land.body + 1]
        self.eye_at = b.above(b.outside(unit(eye)), size(eye) - self.land.R)
        return self.sc.space.look(self.sc.ship.at, self.eye_at), b.outside(ahead), b.outside(up)

    @staticmethod
    def _low(L, p, by):
        """How near a planet's middle a camera can come at a place: over the ground, and the water if you are."""
        high = L.high(unit(p))
        return L.R + by + (max(high, 0.0) if L.sea and size(L.eye()) > L.R else high)

    def _behind(self, at, back):
        """A camera's place, so far from what it follows: nearer if there's a wall, and never in the ground."""
        L, far = self.land, size(back)
        if L.city is not None:
            k = L._city_hit(at, unit(back), far + 0.4) - 0.4
            back = mul(back, max(0.12, min(1.0, k / far)))
        p = add(at, back)
        k = self._low(L, p, 0.4)
        return mul(unit(p), k) if size(p) < k else p

    def eye(self):
        """(where the eye is in metres from your ship, the way it looks, the way up, the field of view)."""
        if self.mode == "race":
            return self._race_cam()
        s, sc, fov = self.sc.ship, self.sc, 62.0
        if self.mode == "foot":
            L = self.land
            eye, aim, up = L.eye(), L.aim(), L.up
            if L.mech is not None:
                tall = mechs.spec(L.mech["kind"], L.mech["who"]).tall
                if self.view == "eyes":
                    eye = self.pic.mech_eye(self) or eye
                elif L.mech["kind"] in citycars.CARS:
                    k = 1.0 + 0.5 * (tall > 2)
                    eye = self._behind(add(L.p, up, 1.4 * k), add(mul(aim, -6.6 * k - min(1.6, L.speed / 26)), up, 1.2))
                elif L.mech["kind"] == "car":
                    p = add(add(L.p, up, 2.9), aim, -8.5 - 2.0 * min(1.0, L.speed / 70))
                    k = max(L.R + L._under_car(unit(p)) + 0.6, self._low(L, p, 0.6))
                    eye = mul(unit(p), k) if size(p) < k else p
                else:
                    p = add(add(add(L.p, up, tall * (0.95 if tall > 5 else 1.35)), aim, -tall * 1.7 - 2.0), L.right(),
                            tall * 0.28)
                    k = self._low(L, p, 0.6)
                    eye = mul(unit(p), k) if size(p) < k else p
                if self.shake > 0:
                    aim = unit(add(aim, [random.random() - 0.5 for _ in range(3)], 0.022 * self.shake))
                return (*self._on_foot_eye(eye, aim, up), 74.0 if self.view == "eyes" else 66.0)
            if self.view != "eyes":
                back = 5.0 if L.riding else 3.1
                if L.mount is not None:
                    back = 3.4 + 1.4 * L.mount.size
                if L.cave is not None:  # (as far back as the rock lets it)
                    a = add(eye, up, 0.1)
                    way, far = add(mul(aim, -back), add(mul(up, 0.25), L.right(), 0.45)), 0.0
                    while far < 1.0 and L.cave.air(*L.in_cave(add(a, way, far + 0.1))) > 0.25:
                        far += 0.1
                    p = add(a, way, far)
                    k = 0.0
                elif L.delfs and L._delf_at(eye) is not None:
                    p, k = self.room_for(eye, add(add(mul(aim, -back), up, 0.25), L.right(), 0.45)), 0.0
                elif L.city is not None:  # (nor through a wall)
                    p, k = self._behind(eye, add(add(mul(aim, -back), up, 0.35), L.right(), 0.55)), 0.0
                else:
                    p = add(add(add(eye, up, 0.35), aim, -back), L.right(), 0.55)
                    k = self._low(L, p, 0.35)
                eye = mul(unit(p), k) if size(p) < k else p
            else:
                eye = add(eye, up, -posture.sink(self.gl))
            if self.bob:
                eye = add(eye, up, 0.025 * self.bob * math.sin(self.t * 9.0) if self.view == "eyes" else 0.0)
            return (*self._on_foot_eye(eye, aim, up), 70.0)
        if self.mode in ("deck", "aboard", "raid"):
            d = self.deck
            c, k = math.cos(d.pitch), math.sin(d.pitch)
            ahead = np.array([math.sin(d.yaw) * c, k, math.cos(d.yaw) * c])
            tall = 1.2 if self.seat is not None else 1.66
            eye = np.array([d.at[0], d.y + tall + 0.02 * self.bob * math.sin(self.t * 9.0), d.at[1]])
            if self.view != "eyes":
                right = np.array([-math.cos(d.yaw), 0.0, math.sin(d.yaw)])
                far = 2.6
                while far > 0.4 and d.inn.floor(*(eye - ahead * far + right * 0.35)[[0, 2]], 0.15) is None:
                    far -= 0.3
                eye = eye - ahead * far + right * 0.35 + np.array([0.0, 0.22, 0.0])
            else:
                eye[1] -= posture.sink(self.gl)
            up = np.array([0.0, 1.0, 0.0])
            if self.door is not None:
                W = self._door_frame()
                R = W[:3, :3]
                return (*self._on_foot_eye(tuple(R @ eye + W[:3, 3]), tuple(R @ ahead), tuple(R @ up)), 70.0)
            if self.house:
                p, i = self.house
                L = self.land
                b = L.layout(p).places[i]
                m = self.pic.store.house(b.kind, p.looks, b.seed)
                w = tuple(p.way)
                e = unit((w[2], 0.0, -w[0]), (1.0, 0.0, 0.0))
                W = frame(e, w, mul(cross(w, e), -1.0), mul(w, L.R + L.high(w))) @ place(
                    (b.at[0], 0.0, b.at[1]), yaw=b.yaw) @ (m.made.frame if m else np.eye(4))
                R = W[:3, :3]
                return (*self._on_foot_eye(tuple(R @ eye + W[:3, 3]), tuple(R @ ahead), tuple(R @ up)), 70.0)
            if self.shake > 0 and self.mode == "raid":
                ahead = ahead + np.array([random.random() - 0.5 for _ in range(3)]) * 0.03 * self.shake
            if self.mode == "raid":
                F, q, base = self.storm_frame()
            elif self.mode == "aboard":
                F, q, base = d.inn.frame, s.q, ZERO
            else:
                p = self.u.places[self.u.you.place]
                m = self._station_model(p)
                F, q, base = m.made.frame, sc.turned(p), sc.rel(p.at)
            R = F[:3, :3]
            E = add(base, ds.qturn(q, tuple(map(float, R @ eye + F[:3, 3]))))
            self.eye_at = sc.space.move(s.at, E)
            return E, ds.qturn(q, tuple(map(float, R @ ahead))), ds.qturn(q, tuple(map(float, R @ up))), 70.0
        # at the controls
        got = self.trip_eye() or self._finale_eye()
        if got is not None:
            self.eye_at = sc.space.move(s.at, got[0])
            return got
        x, y, z = cosmos_view.quat_axes(s.q)
        yaw, pitch = self.free
        if sc.suited and self.view not in ("eyes", "chase"):
            self.view = "eyes"
        if self.walk.climber is not None and self.walk.out:
            E, ahead, top = self.walk.eye()
            self.eye_at = sc.space.move(s.at, E)
            return E, ahead, top, 70.0
        if sc.manned:  # behind the gun
            made, ahead = self.hull_of(), unit(sc.gun)
            n = list(prometheus.SEATS).index(sc.seat) if sc.seat else -1
            at, up, r = made.turrets[n] if made is not None and made.turrets else (
                (0.0, s.spec["long"] * 0.1, 0.0), (0, 1, 0), 1.0)
            top = unit(sub(y, mul(ahead, dot(y, ahead))), y)
            E = add(add(ds.qturn(s.q, tuple(map(float, at))), y, r * 1.5), ahead, -r * 1.2)
            if self.shake > 0:
                ahead = unit(add(ahead, [random.random() - 0.5 for _ in range(3)], 0.02 * self.shake))
            self.eye_at = sc.space.move(s.at, E)
            return E, ahead, top, 62.0
        if self.view == "cockpit":
            made = self.hull_of()
            e = made.eye if made is not None else (0.0, 1.0, s.spec["long"] * 0.2)
            c = self.u.ship
            if cosmos_view.in_a_room(c):  # (in a chair of it, not in the middle of the hull)
                m = self.pic.store.models.get(("aboard", c.kind, c.style))
                e = m.interior.eye if m is not None else e
            E = ds.qturn(s.q, tuple(map(float, e)))
            c = math.cos(pitch)
            ahead = add(add(mul(z, math.cos(yaw) * c), x, -math.sin(yaw) * c), y, math.sin(pitch))
            top = add(mul(y, math.cos(pitch)), add(mul(z, math.cos(yaw)), x, -math.sin(yaw)), -math.sin(pitch))
            fov = 72.0
        else:
            long = s.spec["long"]
            back, high = (5.0, 1.1) if sc.suited else (long * 1.25 + 7.0, long * 0.34 + 1.8)
            q = self.lag if self.lag is not None and not self.parked else s.q
            lx, ly, lz = cosmos_view.quat_axes(q)
            c = math.cos(pitch)
            ahead = add(add(mul(lz, math.cos(yaw) * c), lx, -math.sin(yaw) * c), ly, math.sin(pitch))
            top = add(mul(ly, math.cos(pitch)), add(mul(lz, math.cos(yaw)), lx, -math.sin(yaw)), -math.sin(pitch))
            E = add(mul(ahead, -back), top, high)
            if s.body is not None and s.height < 4000:  # (over the ground, and the water)
                E = self._clear_eye(s.at, E, s.n)
            elif (got := sc.hall()) is not None:         # in a base's hangar, or its door
                E = self._in_a_hall(E, *got)
            elif (k := sc.big_rock(100.0)) is not None and k.key in sc.works:
                far, p = sc.off_face(k, sc.space.move(s.at, E))
                if far < 3.0:
                    E = add(E, ds.qturn(sc.rock_turned(k), perching.up_at(k, sc.work_on(k), p)), 3.0 - far)
            p = self.u.places.get(self.u.you.place)
            p = p if sc.tow is None else self.u.places.get(sc.tow.place)
            if (self.parked or sc.tow is not None) and p is not None and p.dock and \
                    not sc.alongside(p):                 # inside the hangar
                shape = skirmish.SHAPES[p.kind]
                v = sc.inside(p, sc.space.move(s.at, E))
                w, h, deep = shape["bay"]
                e = shape["mouth"]
                v = (max(-w / 2 + 4, min(w / 2 - 4, v[0])), max(-h / 2 + 1.5,
                                                                min(h / 2 - 3,
                                                                    v[1])), max(e - deep + 4, min(e + 60, v[2])))
                E = sub(ds.qturn(sc.turned(p), v), mul(sc.rel(p.at), -1.0))
            fov = 60.0 + 10.0 * min(1.0, s.stride / 2.0e5) + (4.0 if self.acts.get("boost") else 0.0)
        if self.shake > 0:
            r = random.random
            ahead = add(ahead, (r() - 0.5, r() - 0.5, r() - 0.5), 0.02 * self.shake)
        self.eye_at = sc.space.move(s.at, E)
        return E, unit(ahead), unit(top), fov

    # ------------------------------------------------------------------ a frame
    def frame_begin(self, dt):
        """Time goes by. Call it every frame; in state "play" the player's hands are read."""
        self.t += dt
        self.hits = {n for n, b in self.btn.items() if b.pressed}
        self.acts = {}
        self.helm.step(dt)
        self.kit.step(dt)
        if self.then is not None:
            self.black = min(1.0, self.black + dt * 5)
            if self.black >= 1.0:
                got = self.then()
                if got is not False:
                    self.then, self.wait, self.fade = None, "", 1.0
        else:
            self.black = 0.0
            if self.state == "play":
                self.play(dt)
        self._arc_step()
        self._anchor_step()
        self._flag_step()
        if self.state == "play" or self.state == "menu" and self.mode in ("fly", "aboard") and not self.parked or \
                self.mates is not None and self.state in ("menu", "read"):
            self._live(dt)
        self.radio.update(dt)
        self.msg_t -= dt
        self.fade = max(0.0, self.fade - dt * 1.6)
        self.hit = max(0.0, self.hit - dt * 4)
        self.kick = max(0.0, self.kick - dt * 6)
        self.shake = max(0.0, self.shake - dt * 2.5)
        if self.line:
            self.line[2] -= dt
            if self.line[2] <= 0:
                self.line = None
        for q in self.news:
            q[1] -= dt
        self.news = [q for q in self.news if q[1] > 0]
        if self.tune is not None:
            self.tune.update()
        self._noises()
        self.hear(dt, self.state == "play" and self.sc is not None)
        self.reach.step(dt)
        self.stuff.step(dt)
        self.climb.step(dt)
        self.walk.after(dt)
        self.climb.hold_yourself()
        self.pic.step(self, dt)

    def bind(self):
        kind = "deck" if self.mode in ("deck", "aboard") else "mech" if self.mech_on() is not None else self.mode
        if self.walk.out:
            kind = "build" if self.hide.building else "suit"
        self.ctl.lock_wanted = kind != "build" or not self.ctl.mouse
        if self.bound != kind:
            self.bound = kind
            self.ctl.pads.bind(PADS[kind])
        return kind

    def play(self, dt):
        """The player's hands."""
        self.bind()
        if self.trip is not None:
            if self.then is None:
                self._travel(dt)
            return
        tap = self.ctl.tapped
        if self.hide.building:
            return self.hide.play(dt)
        if "escape" in tap:
            return self.open("Log")
        if "tab" in tap or "i" in tap or "menu" in self.hits:
            return self.open("Pack" if self.mode in ("foot", "raid") else None)
        if "m" in tap:
            return self.open("Map")
        if "v" in tap or "h" in self.hits:
            if self.sc.manned:
                self.trick()
            elif self.mode in ("fly", "race") and not self.sc.suited:
                self.view = "chase" if self.view == "cockpit" else "cockpit"
            else:
                self.view = "chase" if self.view == "eyes" else "eyes"
            self.free = [0.0, 0.0]
        self._ducks(dt)
        if self.mode == "fly":
            self._fly(dt)
        elif self.mode == "foot":
            self._walk(dt)
        elif self.mode == "raid":
            self._raiding(dt)
        elif self.mode == "race":
            self._race_hands(dt)
        else:
            self._indoor(dt)

    def _turning(self):
        """How far the look has moved, in radians."""
        dx, dy = self.ctl.look(self.look)
        k = 2.6 / max(300.0, self.ctl.pad.size[1])
        return dx * k * self.steady, dy * k * self.steady

    def _moves(self):
        sx, sy = self.stick.value
        x = self.ctl.axis(("a", "left"), ("d", "right")) + math.copysign(abs(sx)**1.3, sx)
        z = self.ctl.axis(("s", "down"), ("w", "up")) - math.copysign(abs(sy)**1.3, sy)
        k = self.pace
        return k * max(-1.0, min(1.0, x)), k * max(-1.0, min(1.0, z))

    pace = 1.0                                           # how much of your speed you walk at (crouched, half)
    ducks = False                                        # and whether there's any crouching, just now

    def _ducks(self, dt):
        """At a screen: a key to crouch, on your own feet and seen from your own eyes."""
        L, afoot = self.land, self.view == "eyes" and not self.walk.out and not self.weightless
        if self.walk.out and self.hide.weighs:
            posture.keys(self.gl, self.ctl, dt, True, "j" in self.hits)
            return
        if self.mode == "foot":
            afoot = afoot and L is not None and L.mech is None and not L.riding
        else:
            afoot = afoot and self.mode in ("deck", "aboard", "raid") and self.seat is None
        self.ducks = afoot and self.state == "play"
        self.pace = posture.keys(self.gl, self.ctl, dt, self.ducks, "j" in self.hits)

    def _shoots(self, name, *keys):
        c = self.ctl
        return self.btn[name].held or c.down(
            *[k for k in keys if isinstance(k, str)]) or c.locked and any(k in c.buttons
                                                                          for k in keys if isinstance(k, int))

    def _in_a_hall(self, E, k, base, g):
        """A place for the eye that's seen from the ship: in a base's hangar, or before its door."""
        sc, t = self.sc, self.sc.rock_turned(k)
        x, y, z = g.of(ds.qback(t, sc.space.look(k.at, sc.space.move(sc.ship.at, E))))
        (x0, low, deep), (x1, top, _) = g.low, g.top
        if z < -0.8 or sc._door(k.key, g.step) < 0.9:
            x, y, z = max(x0 + 0.8, min(x1 - 0.8, x)), max(low + 0.8, min(top - 0.8, y)), max(deep + 0.8, min(-0.8, z))
        elif z < 6.0:
            x, y = max(0.8 - g.wide / 2, min(g.wide / 2 - 0.8, x)), max(0.8, min(g.high - 0.8, y))
        at = ds.qturn(t, g.out((x, y, z)))
        return sub(at, mul(sc.rel(k.at), -1.0))

    def _fly(self, dt):
        c, sc, s = self.ctl, self.sc, self.sc.ship
        dx, dy = self._turning()
        x, z = self._moves()
        rise = float(c.down("r", "prior") or self.btn["c"].held) - float(c.down("c", "next") or self.btn["d"].held)
        if self.parked:  # you look round, till you leave
            self.free[0] = math.remainder(self.free[0] + dx, 2 * math.pi)
            self.free[1] = max(-1.2, min(1.2, self.free[1] - dy))
            self.near = None
            if self._great_ones(dt, z):
                return
            if rise > 0 or c.tap("space"):
                self._leave()
            elif c.tap("u"):
                self._aboard()
            elif c.tap("f", "e") or "i" in self.hits:
                if self.sea_over() > 2.5:
                    self.say("Too deep to step out")
                    self.sound("ui_error", 0.3)
                    return
                self._dim(self._out, "The lock")
            return
        if sc.tow is not None:                           # (the dock has her: you look round)
            self.free[0] = math.remainder(self.free[0] + dx, 2 * math.pi)
            self.free[1] = max(-1.2, min(1.2, self.free[1] - dy))
            self.near, self.stride, self.aim = None, False, [0.0, 0.0]
            if sc.tow.out and sc.tow.stage == "out":     # (and ahead again by the time she's yours)
                self.free = [v * math.exp(-dt * 2.0) for v in self.free]
            return
        if sc.setting is not None or sc.perched is not None:
            self._on_a_rock(dx, dy, x, rise, z)
            return
        if sc.rising is not None:                        # (she takes herself up: you look round, or ask for her)
            self.free[0] = math.remainder(self.free[0] + dx, 2 * math.pi)
            self.free[1] = max(-1.2, min(1.2, self.free[1] - dy))
            self.near, self.stride, self.aim = None, False, [0.0, 0.0]
            a = self.acts
            a.update(dict.fromkeys(("boost", "fire", "beam", "scan", "missile"), False), thrust=(-x, rise, z),
                     turn=(0.0, 0.0, -c.axis(("q", ), ("e", ))))
            self.helm.feed(a)
            a.update(dict.fromkeys(("boost", "fire", "beam", "scan", "missile"), False))
            return
        if self.free != [0.0, 0.0]:                      # (and ahead again, now she's yours)
            self.free = [v * math.exp(-dt * 5.0) if abs(v) > 1e-3 else 0.0 for v in self.free]
        if self.walk.out:
            self.stride = False
            if self.helm.stage is not None and self.stones.tool():
                rise = min(0.0, rise)                    # (that trigger's the cutter's)
            self.walk.hands(dx, dy, x, rise, z, c.axis(("q", ), ("e", )) * dt * 1.6, c.down("shift_l", "shift_r"),
                            c.tap("space"))
            self._floating()
            return
        if sc.manned:  # (the mouse is the gun's, and her keys are hers)
            self._gunning(dx, dy)
            dx = dy = 0.0
            self.aim = [0.0, 0.0]
        for i, v in ((0, dx * 1.5), (1, dy * 1.5)):
            self.aim[i] += v
        n = math.hypot(*self.aim)
        if n > 1:
            self.aim = [v / n for v in self.aim]
        back = math.exp(-dt * (0.25 if c.mouse and not c.pads.active else 2.2))
        self.aim = [v * back for v in self.aim]
        n = math.hypot(*self.aim)
        k = 0.0 if n < 0.04 else ((n - 0.04) / 0.96)**1.35 / n
        roll = c.axis(("q", ), ("e", ))
        a = self.acts
        # (a ship's own +X is to the left of whoever sits in it: what's right to them is less than nothing to her)
        a.update(thrust=(-x, rise, z), turn=(-self.aim[1] * k, -self.aim[0] * k, -roll),
                 boost=c.down("shift_l", "shift_r"), fire=self._shoots("a", 1), beam=self._shoots("b", 3),
                 scan=self._scope_step(dt) or c.down("h"), missile=c.tap("g") or "j" in self.hits)
        self.helm.feed(a)
        if a["missile"] and a["scan"] and (c.pads.active or self.helm.fly):  # (out of buttons: both)
            a["missile"] = a["scan"] = False
            self.trick()
        with_them = c.tap("p") or c.pads.active and a["scan"] and c.tap("f")
        if sc.podded:
            self.stride = False
            self._in_pod()
            return
        if sc.auto and (n > 0.15 or roll):  # (a hand on the stick takes her back)
            sc.auto = None
            self.note("You have the helm")
        if sc.suited:
            self.stride = False
            self._floating()
            return
        if with_them or "k" in self.hits and self.can_go_along() or "k" in self.hits and sc.may_join():
            self.go_along()
            return
        if c.tap("k"):
            if self.t < self.sure:
                self.get_out()
            else:
                self.sure = self.t + 3.0
                self.say("Again, to leave her")
        if c.tap("j") or "e" in self.hits:
            self.stride = not self.stride
            if self.stride:
                top, why = s.limit()
                if not top:
                    self.stride = False
                    self.say(f"{why} for the stride drive")
                else:
                    self.sound("warp_in", 0.35, 0.8)
        if c.tap("x"):
            s.assist = not s.assist
            self.say("Flight assist on" if s.assist else "Flight assist off: she keeps what you give her")
        if c.tap("t") or "f" in self.hits:
            self._pick()
        if c.tap("n") or "g" in self.hits:
            self.go_there()
        if c.tap("f") or "i" in self.hits:
            self._ask()
        if c.tap("b") or "k" in self.hits:
            self.call_drones()
        if c.tap("y") or "l" in self.hits:
            self.trick()
        if c.tap("o"):
            self.open("Fleet")
        if c.tap("z"):
            self.aim_low()
        if c.tap("u"):
            self._aboard()

    def _on_a_rock(self, dx, dy, x, rise, z):
        """Your ship stands on an asteroid, or is letting herself down on it: you look round, till you lift off."""
        c, sc = self.ctl, self.sc
        self.free[0] = math.remainder(self.free[0] + dx, 2 * math.pi)
        self.free[1] = max(-1.2, min(1.2, self.free[1] - dy))
        self.near, self.stride, self.aim = None, False, [0.0, 0.0]
        self.acts.update(dict.fromkeys(("boost", "fire", "beam", "scan", "missile"), False), thrust=(-x, rise, z),
                         turn=ZERO)
        if sc.setting is not None:
            return
        if c.tap("space"):
            self.acts["thrust"] = (0.0, 1.0, 0.0)
        if c.tap("u"):
            self._aboard()
        elif c.tap("f", "e") or "i" in self.hits:
            self._dim(lambda: self.go_outside() and None, "The lock")
        elif c.tap("o"):
            self.open("Fleet")

    def _hangar_here(self):
        """Whether a base's hangar would take your ship: ("", a hangaring.Plan), (why not, None) or ("", None)."""
        sc = self.sc
        if sc.combat or sc.ship.stride or sc.auto or sc.suited or sc.podded:
            return "", None
        why, plan = sc.may_house()
        if plan is not None:
            far = size(sub(plan.front, sc._seen_from(sc._stones[plan.key], plan.gate)[0]))
            if any(p.dock and size(sc.rel(p.at)) < far for p in sc.near):
                return "", None                          # (there's a harbour that's nearer)
        return why, plan

    def _rock_below(self):
        """The asteroid you could land on by asking, with nothing nearer to be asked: or None."""
        sc = self.sc
        if sc.combat or sc.ship.stride or sc.auto:
            return None
        why, k = sc.may_alight()
        if not why and k is not None and k.sea:          # (the deck of a base)
            far = size(sc.rel(k.at))
            return k if sc.base_on(k) is not None and not any(
                (p.dock or p.kind == "town") and size(sc.rel(p.at)) < far for p in sc.near) else None
        if why or k is None or k.key not in sc.works or any(
                (p.dock or p.kind == "town") and size(sc.rel(p.at)) < 6000 for p in sc.near):
            return None
        return k

    def _gunning(self, dx, dy):
        """The turret you've taken, turned."""
        sc, y = self.sc, self.sc.ship.top
        way = unit(sc.gun)
        side = unit(cross(way, y), self.sc.ship.right)
        way = add(way, side, dx)
        high = max(-0.35, min(1.35, math.asin(max(-1.0, min(1.0, dot(unit(way), y)))) - dy))
        flat = unit(sub(way, mul(y, dot(way, y))), self.sc.ship.ahead)
        sc.gun = add(mul(flat, math.cos(high)), y, math.sin(high))

    def trick(self, to=None):
        """What only a ship like yours can do. to: a system, for a jump drive. Whether it was done."""
        sc, u = self.sc, self.u
        if u.ship.kind == prometheus.KIND and not sc.suited:
            return self._flag_trick()
        g = prototypes.gift(u.ship.kind)
        jumps = prototypes.has(u.ship.kind, "jump")
        if jumps and to is None and not sc.gift_wait():
            c, near = self.course, sc.jumps()
            s = None if c is None or c[0] == "find" else u.places[c[1]].system if c[0] == "place" else c[1]
            way = u.route(u.you.system, s) if s not in (None, u.you.system) else None
            to = next((q for q in (way or [])[::-1] if q in near), None)
            if to is None:
                self.whole, self.picked = True, None
                self.open("Map")
                self.note(f"{prototypes.GIFTS[g][0]}: choose a system")
                return False
        why = sc.use(to)
        if why:
            self.say(why)
            self.sound("ui_error", 0.3)
            return False
        if g == "gunner":
            if sc.manned:
                self.was_view, self.view = self.view, "chase"
                self.say(f"The gun is yours. {self.press('y', 'Y', 'POWER')}: leave it", 3.0)
                if sc.auto:
                    self.said(self.pilot_name(), "I have the helm. Shoot straight.")
            else:
                self.view = getattr(self, "was_view", "chase")
            self.sound("lever", 0.4, 1.2)
        return True

    def pilot_name(self):
        return next((h.name for h in self.u.ship.crew if h.job == "pilot"), "The helm")

    def aim_low(self):
        """Whether your guns are for the engines."""
        self.sc.low = not self.sc.low
        self.say("Aiming for the engines: she's to be taken" if self.sc.low else "Aiming to destroy")
        self.sound("ui_click", 0.3)

    def _floating(self):
        """In a suit: what your keys do."""
        c, s = self.ctl, self.sc.ship
        if c.tap("x"):
            s.assist = not s.assist
            self.say("Jets hold you" if s.assist else "Jets only when you ask")
        if c.tap("t") or "f" in self.hits:
            self._pick()
        if c.tap("b"):
            self.hide.build()
        elif c.tap("f") or "i" in self.hits:
            self.hide.use() or self.hide.weighs or self._ask()
        elif self.hide.weighs and c.tap("e"):
            self.hide.use()

    def get_out(self):
        """You leave your ship, out here: in a suit, or the captain's yacht."""
        self.sure = 0.0
        why = self.sc.may_walk()
        if why and self.sc.ship.deep > 3.0:
            why = "Not under water: come up first"
        if not why and self.sc.bail():
            self.shut()
            return True
        self.say(why or "Not here")
        self.sound("ui_error", 0.3)
        return False

    def go_outside(self):
        """A spacewalk, from a ship of any size: whether you're out."""
        why = self.sc.may_walk()
        if why or not self.sc.walk_out():
            self.say(why or "Not here")
            self.sound("ui_error", 0.3)
            return False
        self.shut()
        return True

    def _answer(self):
        """Somebody wants your ship or your life. She's handed over if you ask for it twice."""
        if self.t < self.sure:
            self.sure = 0.0
            return self.sc.give_up()
        self.sure = self.t + 4.0
        self.say("Again, to hand her over")
        self.sound("alarm", 0.3, 0.8)
        return False

    def _claim(self, m):
        """A ship you're beside: aboard her, or she's yours to send for."""
        sc = self.sc
        if not m.empty:
            return self.go_over(self.u.craft(m.craft))
        c, suit = sc.claim(m), sc.suited
        if c is not None:
            self.sound("lever", 0.4, 0.8)
            self.did("claim", len([o for o in self.u.you.ships if o.prize]))
            if self.u.ship is c:
                self._moved()
            elif not suit:
                self.said(f"The {c.name}'s autopilot", "No crew aboard. Following you.")
        return c

    def call_drones(self):
        """Out they go, or home."""
        sc, c = self.sc, self.u.ship
        if not any(o.drones for o in (c, *self.u.followers())):
            self.say("No drones aboard" if c.bays else "She has no bays for drones")
            return
        sc.drones_out = not sc.drones_out
        self.say("Drones away" if sc.drones_out else "Drones, come home")
        self.sound("ui_confirm", 0.35)

    def _pick(self):
        """The next target: whoever's ahead, then foes, nearest first."""
        sc = self.sc
        got = sc.ahead_of_you()
        if got in (None, sc.target) and (p := sc.station_ahead()) is not None and sc.besiege(p).id != got:
            self.note(f"{p.name}: it's a quarrel once you shoot at it")
            self.sound("ui_click", 0.3, 1.3)
            return
        if got is None or got == sc.target:
            foes = sorted((size(sc.rel(m.ship.at)), m.id) for m in sc.movers.values() if sc._foe(m))
            ids = [i for _, i in foes]
            got = ids[(ids.index(sc.target) + 1) % len(ids)] if sc.target in ids else ids[0] if ids else got
        sc.target = got
        self.sound("ui_click", 0.3, 1.3)

    def _ask(self):
        """Dock at what's near, or land."""
        sc = self.sc
        if sc.demand is not None:
            return self._answer()
        if self._up_to_station():
            return
        m = sc.boards()
        if m is not None:
            self._claim(m)
            return
        t = sc.movers.get(sc.target)
        if sc.boardable(t) == "" and sc.board(t):
            self.sound("missile_launch", 0.4, 0.7)
            self.did("raid")
            return
        if self._world_use() or self._toil_use():
            return
        p = sc.ruin_near()
        if p is not None and p.id != self.u.ship.builds:
            return self.rebuild(p)
        big = sc.lands_on()
        if big is not None:
            if self.switch_to(big):
                self.say(f"Aboard the {big.name}")
            return
        why, plan = self._hangar_here()
        if plan is not None:
            sc.house(plan)
            return
        k = self._rock_below()
        if k is not None:
            if why:
                self.note(why)
            self._tall()
            if not sc.alight(k):
                self.say("There's no room for her on the deck" if k.sea else
                         "Nowhere flat enough to land here: try another side")
            return
        near = [p for p in sc.near if (p.dock or p.kind == "town") and size(sc.rel(p.at)) < 60000]
        if sc.suited:
            near = [p for p in near if p.dock and size(sc.rel(p.at)) < 6000]
            if not near:
                if sc.pickup() is None:
                    self.said("Salvage tug", "We hear you. Nobody's coming in while they're shooting. Sit tight.")
                return
        if not near:
            self.say("Nowhere to dock within 60 km")
            return
        p = min(near, key=lambda p: size(sc.rel(p.at)))
        if p.dock and sc.asked == p.id:
            sc.auto = ("dock", p.id)
            self.say("The harbour has the helm")
        elif p.dock:
            if sc.ask(p):
                self.note(f"Again for the harbour to bring you in: {self.press('f', 'F', 'USE')}")
        elif self.u.hostile("you", p.owner):
            self.said(p.name, "You're not welcome here. Turn about.")
        elif not sc.ship.spec["lands"]:
            self.say("She's too big to land. Take something smaller down")
        else:
            sc.auto = ("land", p.id)
            self.say(f"Landing at {p.name}")

    def press(self, key, name, button):
        return self.helm.words(key) or button if self.ctl.touch else self.helm.words(key) or self.ctl.prompt(key, name)

    # ------------------------------------------------------------------ where to
    def goal_of(self, j):
        """Where a job wants you: ("place", id), ("body", system, number), ("way", ...) on foot, ("mover", id), or
        None."""
        u, g = self.u, j["goal"]
        if j.get("legs") and j.get("city") in u.places:
            return "place", j["city"]
        if j.get("ready"):
            return ("place", j["from"]) if j["from"] in u.places else None
        if j.get("mark"):
            s, b = map(int, j["mark"]["on"].split(":"))
            return "way", s, b, tuple(j["mark"]["way"])
        if j.get("agent"):
            a = u.agents.get(j["agent"])
            return ("place", a.to or a.here) if a else None
        key = g["key"][0] if isinstance(g["key"], list) and g["key"] else g["key"]
        if g["type"] in ("visit", "pass") and key in u.places:
            return "place", key
        if g["type"] == "bring":
            return "place", g["key"].split(":")[0]
        if g["type"] == "scan" and ":" in str(key):
            s, b = map(int, key.split(":"))
            return "body", s, b
        if g["type"] in ("wake", "beat_grey") and u.hollow:
            return "place", u.hollow["well"]
        if g["type"] == "system":
            way = u.route(u.you.system, int(key))
            return ("place", u.gate(u.you.system, way[1]).id) if way and len(way) > 1 else None
        return None

    def set_course(self, to, words=""):
        self.course = to
        if to:
            self.note(f"Course: {words or self.course_name()}")

    def course_name(self):
        c = self.course
        if not c:
            return ""
        if c[0] == "place":
            return self.u.places[c[1]].name
        if c[0] == "find":
            return next((f.name for f in self.sc.finds if f.key == c[1]), "a signal")
        return self.u.systems[c[1]].bodies[c[2]]["name"]

    def course_at(self, course=None):
        """Where a course leads, on this system's chart (a gate on the way, for another's), or None."""
        c, u = course or self.course, self.u
        if not c:
            return None
        if c[0] == "find":
            return next((f.at for f in self.sc.finds if f.key == c[1]), None)
        s = u.places[c[1]].system if c[0] == "place" else c[1]
        if s != u.you.system:
            way = u.route(u.you.system, s)
            return u.gate(u.you.system, way[1]).at if way and len(way) > 1 else None
        if c[0] == "place":
            return u.places[c[1]].at
        b = self.sc.space.bodies[c[2] + 1]
        if c[0] == "way":
            return b.above(b.outside(c[3]), self.land.high(c[3]) if self.land and self.land.body == c[2] else 0.0)
        return b.at

    def go_there(self):
        """The autopilot, to where the course (or the first job) leads."""
        sc, u = self.sc, self.u
        if sc.auto:
            sc.auto, self.stride = None, False
            self.say("You have the helm")
            return
        if self.course is None:
            self.course = next((g for g in map(self.goal_of, u.you.jobs) if g), None)
        c = self.course
        if c is None:
            self.say("No course set: open the map")
            return
        s = u.places[c[1]].system if c[0] == "place" else u.you.system if c[0] == "find" else c[1]
        if s != u.you.system:
            way = u.route(u.you.system, s)
            if not way:
                self.say("There's no way there")
                return
            sc.auto = "go", u.gate(u.you.system, way[1]).id, True
        elif c[0] == "place":
            p = u.places[c[1]]
            lands = p.kind == "town" and sc.ship.spec["lands"] and not u.hostile("you", p.owner)
            sc.auto = ("dock" if p.dock else "land" if lands else "go", p.id)
        elif c[0] == "find":
            sc.auto = "at", self.course_at()
        else:
            b = sc.space.bodies[c[2] + 1]
            up = b.outside(c[3]) if c[0] == "way" else unit(sub(sc.ship.at, b.at))
            sc.auto = "at", b.above(up, max(9000.0, b.air * 4) if c[0] == "way" else b.small * 0.45)
        self.say(f"Autopilot: {self.course_name()}")
        self.sound("ui_confirm", 0.35)

    # ------------------------------------------------------------------ on foot
    def _walk(self, dt):
        c, L = self.ctl, self.land
        self._fire_support()
        self._map_key()
        if L.mech is not None:
            self._drive(dt)
            return
        dx, dy = self._turning()
        x, z = self._moves()
        if "d" in self.hits:
            self.running = not self.running
        run = c.down("shift_l", "shift_r") or self.running and c.touch
        self.climb.outside(dt, (x, z), run, c.down("space") or self.btn["c"].held)
        if self.climb.held:  # (your hands are full)
            self.acts.update(move=(0.0, 0.0), run=False, jump=False, look=(dx, -dy), scan=False, fire=False, dig=False)
            self.bag.step(dt, False)
            return
        a = self.acts
        if self.building:
            fire = c.tap(1) and c.locked or "a" in self.hits
            if c.tap("r") or "g" in self.hits:
                self.turned += 1
            if c.wheel:
                k = BUILD.index(self.building) + (1 if c.wheel < 0 else -1)
                self.building = BUILD[k % len(BUILD)]
            if fire:
                self._build()
            elif c.tap(3) or "b" in self.hits:
                self._unbuild()
            a.update(fire=False, dig=False)
        else:
            if c.tap("g"):
                self.kit.throw()
            a.update(fire=self.kit.armed and self._shoots("a", 1), dig=self._shoots("b", 3) and not L.riding)
            if c.wheel or c.tap("x") or "g" in self.hits:
                self._gun(1 if c.wheel <= 0 else -1)
            for i, k in enumerate("1234"):
                if c.tap(k) and i < len(L.f["guns"]):
                    L.f["gun"] = L.f["guns"][i]
        self.bag.step(dt, not self.building and self._shoots("a", 1))
        if c.tap("b") or "f" in self.hits:
            self._plan()
        if c.tap("l"):
            self.torch = not self.torch
        a.update(move=(x, z), run=run, jump=c.down("space") or self.btn["c"].held, look=(dx, -dy), scan=c.tap("q") or
                 "e" in self.hits)
        self.near = self._to_use()
        self._foresee(self.near)
        if (c.tap("e", "f") or "i" in self.hits):
            if L.riding:
                L.get_off()
            elif self.near is not None:
                self._use(self.near)

    def _gun(self, k):
        f = self.land.f
        f["gun"] = f["guns"][(f["guns"].index(f["gun"]) + k) % len(f["guns"])]
        self.sound("equip", 0.25, 1.4)

    def _to_use(self):
        """What's in reach: a Thing, or "ship"."""
        L, kept = self.land, self.u.you.more.get("ship_way")
        t = L.near()
        if t is None and L.cave is None and kept and kept[0] == L.system and kept[1] == L.body:
            q = mul(tuple(kept[2:]), size(L.p))
            if size(sub(q, L.p)) < self.sc.ship.spec["long"] * 0.62 + 4.0:
                return "ship"
        return t

    def _use(self, t):
        L, u = self.land, self.u
        if t == "ship":
            self._dim(self._board, "Aboard")
            return
        if t.kind == "door":
            self._dim(lambda: self._indoors(t))
            return
        if t.kind == "folk":
            self._suspect(t)
            self.facing = t.more.get("mob", 0)
            m = L.mobs.get(self.facing)
            p = u.places.get(t.more.get("town"))
            owner = p.owner if p else t.site.owner if t.site else "league"
            if m is not None:
                m.way = L._flat(sub(L.p, m.p), m.up if hasattr(m, "up") else unit(m.p))
            self.said(t.name.split(",")[0], O.chat(u, t.name, owner))
            giver = p or t.site
            if giver is not None:
                n = L.hand(giver)
                if n:
                    self.note(f"Handed over: {n}")
                if t.more.get("jobs") or t.more.get("trade"):
                    self.giver = giver
                    self.open("Jobs")
            return
        if t.kind in ("mouth", "up"):
            self.building = None
            self._dim(lambda: L.use(t), "Down" if t.kind == "mouth" else "Up")
            return
        got = L.use(t)
        if got in ("fed", "pat", "mount"):
            self.sound("chirp" if got != "mount" else "equip", 0.35, 0.8)
            if got == "mount":
                self.building = None
        elif got == "skiff":
            self.sound("engine_jet", 0.3, 1.5)
        elif got == "mech":
            self.sound("lever", 0.45, 0.7)
            self.building = None
            self.did("mech")
        elif got == "drill":
            self.sound("pickup", 0.4)
        elif got == "bed":
            L.sleep(t)
            self._dim(self._sleep, "Sleep")
        elif got == "fallen":
            self.open("Bases")
        elif got in ("bench", "crate"):
            self.at_bench = t
            self.open("Pack")

    def _sleep(self):
        if self.mates is not None:  # (nobody has their time to themselves)
            self.note("You lie down for a while. The others are about, so it's no later")
            return
        self.sc.rest(420.0)
        self.note("You sleep until the light changes")
        self.save()

    def _plan(self):
        """Start (or stop) building."""
        L = self.land
        if self.building:
            self.building = None
            return
        if L.riding:
            return
        if L.cave is not None:
            self.say("Not down here")
            return
        b = L.base_near(60.0)
        if b is None:
            if L.built(L.up, 20.0):
                self.say("Not here: this ground's somebody's")
                return
            b = L.found()
            if not isinstance(b, dict):
                self.say(str(b))
                return
            self.pic.lands[L.body].cleared()
            self.note("A base is begun here. It's yours")
        self.building = "floor"

    def _aimed(self):
        L = self.land
        b = L.base_near(60.0)
        if b is None:
            return None, None
        q = L.aimed(b, self.building)
        if q is not None:
            q["r"] = (q["r"] + self.turned) % 4
        return b, q

    def _build(self):
        b, q = self._aimed()
        if q is None:
            return
        why = self.land.build(b, q)
        if why:
            self.say(why, 1.6)
            self.sound("ui_error", 0.3)
        else:
            self.sound("build_complete", 0.5)

    def _unbuild(self):
        b, q = self._aimed()
        if q is None:
            return
        for p in list(b["pieces"]):
            if all(p[k] == q[k] for k in ("kind", "x", "y", "z")):
                self.land.unbuild(b, p)
                self.sound("dig", 0.4)
                return

    def _pin(self):
        """Something for the compass, when the story wants old stones read."""
        s, L = self.tale.stage(self.u), self.land
        if s is None or L is None or s["goal"][0] not in ("lore", "landmark"):
            return
        want = ("stone", "bones", "ruin") if s["goal"][0] == "lore" else None
        k = next((q for q in L.sites_near(L.up) if (want is None or q.kind in want) and q.key not in L.f["known"]),
                 None)
        j = self.tale.job(self.u)
        if k is not None and j is not None:
            j["mark"] = {"on": L.key, "way": list(k.d)}

    # ------------------------------------------------------------------ indoors
    def _indoor(self, dt):
        c, d = self.ctl, self.deck
        dx, dy = self._turning()
        x, z = self._moves()
        if "d" in self.hits:
            self.running = not self.running
        d.yaw = math.remainder(d.yaw - dx, 2 * math.pi)
        d.pitch = max(-1.3, min(1.3, d.pitch - dy))
        run = c.down("shift_l", "shift_r") or self.running and c.touch
        if self.seat is not None:
            if x or z or c.tap("e", "f", "space") or "i" in self.hits or "c" in self.hits:
                self.stand()
            self.near = None
            return
        self._map_key()
        busy = self._arc_hands()
        was = d.at
        self._stride((x, z), dt, run)
        if d is self.way_deck and self.way.step((d.at[0], d.y, d.at[1]), (math.sin(d.yaw), 0.0, math.cos(d.yaw))):
            return
        if self.mode == "deck" and not self.house and self._in_ship(d.at) and not self._in_ship(was):
            d.at = was
        if busy:
            return
        self.near = self._to_use_inside()
        if c.tap("p") or "a" in self.hits:
            self.hunt() or self.storm_in()
        elif c.tap("e", "f") or "i" in self.hits:
            self._use_inside(self.near)

    def _stride(self, move, dt, run):
        """On your feet indoors: walking, jumping, or up something by your hands."""
        d = self.deck
        jump = self.ctl.tap("space") or "c" in self.hits
        if self.climb.indoors(dt, move, run, jump):
            return
        was = d.lift
        d.walk(move, dt, run, cybernetics.body(self.u)["jump"] if jump and self.trip is None else 0.0)
        if was and not d.lift:
            self.sound("footstep_wood", 0.4, 0.8)

    def _report(self, h):
        """What one of your crew has to say."""
        c, r = self.u.ship, random
        if h.owed:
            return f"That's {h.owed} payday{'s' * (h.owed > 1)} missed, Captain. I'm a patient person. Not a saint."
        if h.ready:
            return "I've learnt all I'm going to at this grade, Captain. If you were thinking of a promotion."
        if c.hull < 0.6:
            return "She's holed, Captain. We're doing what we can with what we've got."
        lines = {
            "pilot": ("She pulls a little to port. I've stopped apologising for it.",
                      "Say when, and I'll take the watch."),
            "gunner": ("All mounts clear, Captain.", "I'd sooner not need them. But I'd sooner have them."),
            "engineer": ("Mind the panel. It's not dangerous. It's just hot, and dangerous.",
                         "She'll hold. She always says she won't, and she does."),
            "purser": ("I got us two credits off a crate of bolts. It was a good crate.", "Never pay the first price."),
            "marine": ("We've drilled twice today. The bulkheads are terrified.", "Point at a hatch, Captain.")
        }[h.job]
        return r.choice(lines)

    def _in_ship(self, at):
        """Whether a place on a hangar's floor is under your ship's belly."""
        p, s = self.u.places[self.u.you.place], self.sc.ship
        if self.sc.alongside(p) or self.arc_level:
            return False
        m = self._station_model(p)
        x, _, z, _ = skirmish.SHAPES[p.kind]["pads"][self._berth(p)]
        F = m.made.frame
        q = F[:3, :3] @ np.array([at[0], 0.0, at[1]]) + F[:3, 3]
        long = s.spec["long"]
        return ((q[0] - x) / (long * 0.15 + 0.4))**2 + ((q[2] - z) / (long * 0.42 + 0.4))**2 < 1.0

    def _to_use_inside(self):
        d = self.deck
        t = d.near(seats=True)
        if t is not None:
            return t
        if self.mode == "aboard":
            way = d.inn.way_out
            if math.dist(d.at, way) < 2.2 and (self.parked or not self.sc.may_walk()):
                return "out" if self.parked else "space"
            return self._flag_near() or \
                (self._arc_near() if self.flag_here() else None)
        if self.door is not None:
            return self._to_use_city()
        if self.house:
            r = next((r for r in d.inn.rooms if r.name == "out"), None)
            if r is not None and r.x0 - 0.5 < d.at[0] < r.x1 + 0.5 and r.z0 - 1.6 < d.at[1] < r.z1 + 1:
                return "out"
            return None
        if self.arc_level or self._arc_near():
            return self._arc_near()
        p, s = self.u.places[self.u.you.place], self.sc.ship
        if cosmos_anchor.ours(p):
            return self._anchor_near(p)
        x, _, z, _ = skirmish.SHAPES[p.kind]["pads"][self._berth(p)]
        F = self._station_model(p).made.frame
        at = F[0, 3] + d.at[0] * F[0, 0], F[2, 3] + d.at[1] * F[2, 2]
        near = s.spec["long"] * 0.62 + 4.0 if s.spec["size"] in "SM" else 18.0
        return "ship" if math.hypot(at[0] - x, at[1] - z) < near else None

    def _use_inside(self, t):
        if t is None or self._cyber_use(t) or self._city_use(t) or self._arc_use(t) or \
                self._flag_use(t):
            return
        if t == "ship":
            self._dim(self._board, "Aboard")
        elif t == "rock":
            self._dim(self._to_rock, "The lock")
        elif t == "out":
            self._dim(self._outdoors if self.house else self._out)
        elif t == "space":
            self._dim(lambda: self.go_outside() and None, "The lock")
        elif getattr(t, "what", "") == "helm":
            self.mode, self.deck, self.near = "fly", None, None
            self.view = "cockpit" if self.view == "eyes" else self.view
        elif isinstance(t, O.Folk):
            self.talking = t
            t.yaw = math.atan2(self.deck.at[0] - t.at[0], self.deck.at[1] - t.at[1]) if not t.stays else t.yaw
            h = next((h for h in self.u.ship.crew if h.id == t.hand), None) if t.hand else None
            if h is not None:
                self.said(f"{h.name}, {h.title.lower()}", self._report(h))
                return
            self.said(t.name, O.chat(self.u, t.name, self.deck.faction))
            self.giver = None
            page = {
                "goods": "Trade", "missions": "Jobs", "ships": "Ships", "crafting": "Pack", "healing": "Pack",
                "arms": "Pack", "bar": "Jobs"
            }.get(t.what)
            if t.what == "healing":
                f = O.foot(self.u)
                f["health"] = cosmos_cyber.Y.most(self.u)
                self.note("The medic sees to you")
            if page and self.mode == "deck":
                self.open(page)
        elif t.kind == "bed":
            self._dim(self._sleep_ship, "Sleep")
        elif t.kind == "console":
            self.open("Map")
        elif t.kind == "sit":
            self.sit(t)

    def _sleep_ship(self):
        if self.parked and self.mates is None:
            self.sc.rest(300.0)
        f = O.foot(self.u)
        f["health"] = f["health"] if cosmos_cyber.Y.trades(self.u) else cosmos_cyber.Y.most(self.u)
        self.note("You wake, and it's later" if self.mates is None else "You feel better for that")

    # ------------------------------------------------------------------ the rules go on
    def _live(self, dt):
        a, sc, u = self.acts, self.sc, self.u
        self.slow += dt
        self._settles()
        if self.mode == "foot":
            sc.step(dt)
            L = self.land
            L.step(dt, a.get("move", (0.0, 0.0)), a.get("run", False), a.get("jump", False), a.get("look", (0.0, 0.0)),
                   a.get("fire", False), a.get("dig", False), a.get("scan", False))
            self._foot_events()
            if self.mode != "foot":  # (it's a ship again, and flying)
                return
            k = min(1.0, L.speed / 3.4) if L.on and not L.riding else 0.0
            self.bob += (k - self.bob) * min(1.0, dt * 8)
            self._footsteps(dt, L.speed if L.on and not L.riding else 0.0,
                            "footstep_grass" if L.kind in ("terran", "jungle", "ocean") else "footstep_gravel")
            self._support_step(dt)
            if self.orbiting():
                if not sc.auto:
                    sc.auto = ("hold", None)
            elif not (sc.docked or sc.ship.landed):
                sc.ship.landed = True
        elif self.mode == "race":
            self._race_live(dt)
        elif self.mode == "raid":
            sc.step(dt)
            if self.deck is not None and self.then is None:
                self._raid_goes(dt)
        elif self.parked:
            sc.step(dt)
            if self.deck is not None:
                self._deck_goes(dt)
                self._city_live(dt)
                self._cyber_live(dt)
        else:
            hands = {k: a[k] for k in ("thrust", "turn", "boost", "fire", "missile", "beam", "scan") if k in a}
            if self.mode == "aboard":
                self._deck_goes(dt)
                if not sc.auto:
                    sc.auto = ("hold", None)
            if sc.auto and sc.auto[0] == "land":
                p = u.places[sc.auto[1]]
                if p.system == u.you.system and self.land is not None and self.land.body == p.body:
                    sc.auto = "land", p.id, self._pad(self.land, p)
            s = sc.ship
            self._near_ground()
            self.stones.step(dt)
            self.hide.step(dt)
            self.walk.step(dt)
            self.stones.cut(dt)
            sc.step(dt, stride=self.stride, **hands)
            if self.stride and (s.held or sc.auto):
                if s.held and not sc.auto:
                    self.say(f"The drive won't carry: {s.held.lower()}" if s.held else "")
                self.stride = False
            if self.lag is None:
                self.lag = s.q
            side = 1.0 if sum(m * n for m, n in zip(self.lag, s.q)) >= 0 else -1.0
            self.lag = ds.qunit(tuple(p + (q * side - p) * min(1.0, dt * 7) for p, q in zip(self.lag, s.q)))
            if sc.beam is not None:
                e = ds.qturn(s.q, (0.0, -s.spec["long"] * 0.06, s.spec["long"] * 0.4))
                self.beam = e, add(e, s.ahead, sc.beam or 600.0)
            else:
                self.beam = None
        if self.mode != "fly" or self.parked:
            self.beam = None
        self._space_events()
        if self.slow > 0.5:
            self.slow = 0.0
            self._now_and_then()

    def _deck_goes(self, dt):
        d = self.deck
        d.step(dt)
        self.bob += (min(1.0, d.speed / 2.9) - self.bob) * min(1.0, dt * 8)
        self._footsteps(dt, d.speed, "footstep_stone")

    def _footsteps(self, dt, speed, name):
        self.steps += dt * speed / (1.5 if speed < 4 else 2.3)
        if self.steps > 1.0:
            self.steps -= 1.0
            self.sound(name, 0.16 * posture.quiet(self.gl), random.uniform(0.9, 1.1))

    def _near_ground(self):
        """The land under you is made as you come down to it."""
        s = self.sc.ship
        if s.body is None or s.body.star or self.pic.system is not self.u.system:  # (just jumped)
            return
        i = self.sc.space.bodies.index(s.body) - 1
        if self.pic.planets[i].gas:
            return
        if s.height < 60000:
            way = tuple(map(float, s.body.inside(s.n)))
            self._land_on(i, way)
            if self.slow < 0.02 or self.slow >= 0.5 and s.height < 3500:
                self.land.over(way)
        elif self.land is not None and s.height > 200000:
            self.land = None

    def _now_and_then(self):
        u, sc = self.u, self.sc
        if self.tale.step(self):
            self.save()
        for q in u.news[self.heard:]:
            if self.heard:
                self.note(q[1])
        self.heard = len(u.news)
        self._clans_said()
        if u.beaten():
            self.did("beat_grey")
            if u.prometheus() is not None:
                self.did("prometheus")
            self._finale_due()
        if any(prototypes.is_one(c.kind) and c.yours for c in u.you.ships):
            self.did("prototype")
        s = self.tale.stage(u)
        if s and s.get("foes") and self.mode == "fly" and not self.parked and sc.ship.height > 1.5e5 and \
                (self.mates is None or self.mates.c.leads()):
            t = self.tale.state(u)
            if not [m for m in sc.movers.values() if m.name == s["foes"][1]] and t.get("sent") != u.time // 90:
                t["sent"] = u.time // 90
                j = self.tale.job(u)
                n = max(1, j["goal"]["n"] - j["goal"]["got"]) if j else 1
                wing, name, side = s["foes"]
                sc.ambush(wing[:n], 7000.0, name, side, s.get("say"))
        if self.land is not None:
            got = getattr(self.land, "changed", None)
            if got is not None and self.land.body in self.pic.lands:
                self.land.changed = None
                self.pic.lands[self.land.body].cleared()
        self.saved += 0.5
        if sc.raid is not None and sc.raid.you and sc.clamped is not None:
            self.storm_model()  # (to be ready as the door opens)
        if self.saved > 90 and not self.committed and (self.parked or not sc.combat):
            self.save()
            self.saved = 0.0
        self.did("money", u.you.money)

    def to_dict(self):
        """What to save."""
        L = self.land
        mode = "foot" if self.mode == "foot" or self.house else "fly"
        if self.mode == "foot" and L.mech is not None and L.mech.get("craft"):  # (she's where you are)
            self.u.you.more["ship_way"] = [L.system, L.body, *map(float, L.up)]
            self.u.ship.hull = max(0.02, L.mech["health"])
        self.u.you.more["game"] = {
            "mode": mode, "landed": bool(self.sc.ship.landed),
            "way": list(L.surface_way()) if mode == "foot" and L is not None else None
        }
        return self.u.to_dict()

    def where(self):
        """Where you are, in words."""
        u, s = self.u, self.sc.ship
        p = u.places.get(u.you.place)
        if self.mode == "race":
            return self.race.way["name"]
        if self.mode == "foot" or self.house:
            if self.land.under is not None:
                return self.land.under.name
            near = next((q for q in self.land.towns if math.dist(q.way, self.land.up) * self.land.R < max(
                600.0, citylife.reach(q) + 60.0)), None)
            return near.name if near else self.land.info["name"]
        if p is not None:
            return p.name
        return f"near {s.body.name}" if s.body is not None and not s.body.star else u.system.name

    # ------------------------------------------------------------------ what's happened
    def _space_events(self):
        sc, u, pic = self.sc, self.u, self.pic
        for e in sc.take():
            k = e[0]
            if self._giant_event(e) or self._arc_event(e) or self._world_event(e) or self._flag_event(e):
                continue
            if k == "fire":
                m = sc.movers.get(e[3])
                pic.muzzle(e[1], {"S": 0.3, "M": 0.6}.get(e[2], 1.0), m.side if m else "you")
                far = size(e[1])
                if far < 3000 and self.mode != "foot":
                    self.sound("plasma_bolt" if e[2] in ("L", "XL", "XXL") else "laser", 0.22 / (1 + far / 500),
                               random.uniform(0.9, 1.1), at=self.afar(e[1]))
            elif k == "zap":
                pic.zap(e[1], e[2], e[3])
                if size(e[1]) < 1500 and random.random() < 0.5:
                    self.sound("laser", 0.12, random.uniform(1.6, 1.9), at=self.afar(e[1]))
            elif k == "beams":  # (a suit of Genome Corp's)
                pic.ray(e[1], e[2], (1.6, 0.45, 0.85), 0.16, 0.10)
                if e[3]:
                    pic.hit(e[2], 1.0)
                if random.random() < 0.6:
                    self.sound("laser", 0.12, random.uniform(0.62, 0.72), at=self.afar(e[1]))
            elif k == "clue":
                self.note(f"In its log: {e[1][0].lower()}{e[1][1:]}")
                self.did("clue")
            elif k == "launch":
                self.sound("warp_in", max(0.12, 0.3 - size(e[1]) / 3000), 1.4, at=self.afar(e[1]))
            elif self._toil_event(e):
                pass
            elif k == "landed-on":
                self.note(f"The {e[1]} is aboard the {e[2]}")
            elif k == "pop":
                pic.boom(e[1], e[2])
                self.sound("explosion", min(0.3, 300 / (300 + size(e[1]))), 1.5, at=self.afar(e[1]))
            elif k == "drone":
                if e[1] == "lost":
                    self.note(f"A {e[2]} is lost", False)
                elif e[1] == "out":
                    self.sound("lever", 0.2, 1.5)
            elif k == "traded":
                verb = "Sold" if e[1] == "sell" else "Bought"
                self.note(f"{verb} {e[3]:.0f} t of {GOODS[e[2]][0].lower()} for {credits(e[4])}" if e[3] else
                          f"No deal over the {GOODS[e[2]][0].lower()}", bool(e[3]))
                self.sound("coin" if e[3] else "ui_error", 0.35)
                if e[1] == "sell" and e[4]:
                    self.did("sold", e[4])
            elif k == "mine":
                self.sound("lever", 0.3, 0.6, at=self.afar(e[1]))
            elif k == "missile":
                self.sound("missile_launch", 0.4)
            elif k == "hit":
                pic.hit(e[1], e[2], e[3])
                if not e[3] and sc.target in sc.movers and size(sub(sc.rel(sc.movers[sc.target].ship.at), e[1])) < 200:
                    self.hit, self.kill = 1.0, False
                    pic.quiet[sc.target] = pic.time + 0.25
            elif k == "boom":
                pic.boom(e[1], e[2])
                self.sound("explosion", min(0.7, 900 / (300 + size(e[1]))), 1.0 if e[2] < 60 else 0.7,
                           at=self.afar(e[1]))
                self.shake = max(self.shake, min(1.0, 120 / (20 + size(e[1]))))
                if type(e) is Told or len(e) > 3:  # (a friend's doing, or something in their program)
                    continue
                self.hit, self.kill = 1.0, True
                s = self.tale.stage(u)
                if s and s["goal"][0] == "foes" and size(e[1]) > 1.0:
                    u.note("foes")
                self.did("kill")
            elif k == "won":  # (your shot, and a ship that a friend's program flew)
                self.hit, self.kill = 1.0, True
                s = self.tale.stage(u)
                if s and s["goal"][0] == "foes":
                    u.note("foes")
                self.did("kill")
            elif k in ("hull", "shield"):
                self.shake = max(self.shake, 0.7 if k == "hull" else 0.25)
                if k == "shield":
                    pic.quiet["shield"] = pic.time + 0.3
                self.sound("shield_hit" if k == "shield" else "bump", 0.35)
                rumble.pulse(0.15, 0.5 if k == "hull" else 0.2)
            elif k == "gift":
                t = prototypes.GIFTS[e[2]][0]
                m = sc.movers.get(e[1])
                if e[1] == 0:
                    self.say(t, 2.0)
                elif m is not None and size(sc.rel(m.ship.at)) < 15000:
                    self.note(f"The {m.name}: {t.lower()}", m.side == "you")
                self.sound({"veil": "ward_cast", "decoy": "ward_cast", "blink": "warp_in", "lance": "ray",
                            "salvo": "missile_launch", "bubble": "shield_up", "pulse": "thunder"}.get(e[2], "lever"),
                           0.45 if e[1] == 0 else 0.2, at=None if e[1] == 0 or m is None else self.afar(m))
            elif k == "veil":
                pic.ring(e[1], e[2] * 1.3, (0.6, 0.4, 1.2), 0.8)
            elif k == "blink":
                pic.ray(e[1], add(e[1], e[2]) if e[4] else mul(e[2], -1.0), (0.4, 1.0, 1.3), e[3] * 0.12, 0.5)
                pic.ring(e[1] if e[4] else mul(e[2], -1.0), e[3] * 1.6, (0.4, 1.0, 1.3), 0.7)
                if e[4] == 0:
                    self.fade = 0.35
            elif k == "lance":
                pic.ray(e[1], e[2], cosmos_view.FIRE.get(e[3], cosmos_view.FIRE["league"]), max(1.5, e[4] * 0.02), 0.9)
                self.shake = max(self.shake, 0.6 if size(e[1]) < 600 else 0.0)
            elif k == "pulse":
                pic.ring(e[1], e[2], (0.7, 0.9, 1.3), 1.6)
            elif k == "arc":
                pic.arc(e[1], e[2])
                if size(e[1]) < 4000:
                    self.sound("arc_weld", 0.2, random.uniform(0.9, 1.3), at=self.afar(e[1]))
            elif k == "held":
                self.note("Something's holding her: the drives won't start", False)
                self.stride = False
                self.sound("alarm", 0.3, 0.7)
            elif k == "spool":
                self.note(f"The {e[2]} is about to jump: her engines, quickly", False)
                self.sound("whine", 0.4, 0.7)
            elif k == "away":
                pic.ring(e[1], e[2] * 2.0, (0.4, 0.6, 1.3), 1.4)
                pic.flash.append([e[1], e[2] * 3.0, (0.6, 0.8, 1.3), 0.8, 0.8])
                self.note(f"The {e[3]} has jumped away", False)
                self.sound("warp_in", 0.4, 0.7, at=self.afar(e[1]))
            elif k == "rammed":
                pic.hit(e[1], 3.0, True)
                self.shake = 1.0
                self.sound("car_crash", 0.5, 0.7)
            elif k == "bump":
                self.shake = 1.0
                self.sound("bump", 0.5, 0.7)
            elif k in ("splash", "surfaced"):
                hard = e[1] > ds.SPLASH and k == "splash"
                pic.splash(sc, e[1])
                self.shake = max(self.shake, min(1.0, e[1] / 150.0) if k == "splash" else 0.15)
                self.sound("splash", 0.6 if k == "splash" else 0.35, 0.6 if hard else 0.9)
                if hard:
                    self.note(f"Too fast into the water: {e[1]:.0f} m/s. Under {ds.SPLASH:.0f} does no harm", False)
            elif k == "engines":
                t = sc.movers.get(e[1])
                if e[1] == sc.target or t is not None and t.quarry == 0:
                    self.note(f"{e[2]}'s engines are out" + (": the marines can go" if sc.marines() else ""))
                self.sound("shield_down", 0.4, 0.7)
            elif k == "raid":
                if e[1] == "back" and sc.podded and self.mode == "fly":
                    self.note("It's off. Back to your ship", False)
                if e[1] in ("breach", "fight"):
                    self.sound("arc_weld" if e[1] == "breach" else "door_slam", 0.3, 0.8)
                elif e[1] == "lost":
                    self.sound("alarm", 0.3, 0.7)
            elif k == "cry":
                self.sound("hurt", 0.25, 0.9)
            elif k == "killed":
                self.note(f"{e[1]} is dead", False)
            elif k == "din":
                self._din(e[1], e[2])
            elif k == "storm":
                self._dim(self._go_in, "The door")
            elif k == "help":
                self.note(f"They need you over there. {self.along_key()}: take a pod to them", False)
                self.sound("alarm", 0.35, 1.1)
            elif k == "clamped":
                self.say("Got hold", 2.0)
                self.shake = 0.8
                self.sound("bump", 0.5, 0.6)
                rumble.pulse(0.2, 0.7)
            elif k == "slain":
                self._slain(e[1])
                return
            elif k == "ours":
                self.say(f"The {e[1]} is yours", 4.0)
                self.did("claim", len([o for o in u.you.ships if o.prize]))
            elif k == "seized":
                self.say(f"{e[1]} is yours", 4.0)
                self.sound("level_up", 0.45)
                self.did("seize")
                if not self.committed:
                    self.save()
            elif k == "built":
                self.say(f"{e[1]} is open", 4.0)
                self.sound("build_complete", 0.5)
                self.did("found")
                self.save()
            elif k == "ruined":
                self.say(f"{e[1]} is destroyed", 4.0)
                self.did("ruin")
            elif k == "bailed":
                self._bailed(e)
            elif k == "walk":
                self._walks(e[1])
            elif k == "demand":
                self.sure = 0.0
                self.sound("alarm", 0.45, 0.7)
                self.note(f"{self.press('f', 'F', 'USE')} twice: hand the {u.ship.name} over, and you all go free. "
                          "Shoot, or wait: it goes on", False)
            elif k == "refused":
                self.sound("alarm", 0.35)
            elif k == "given up":
                self.note(f"The {e[1]} is theirs. They'll leave you be till you dock, or board another "
                          "ship" if e[3] else "They want the yacht as well. Run!", e[3])
                self.did("give up")
            elif k == "abandoned":
                self.note(f"They've left the {e[2]}: she's anybody's")
                self.sound("ui_confirm", 0.35)
            elif k == "claimed":
                self.note(f"The {e[1]}, {ds.called(e[2])}, is yours")
                if genomeships.theirs(u.ship.kind) or any(genomeships.theirs(c.kind) and c.name == e[1]
                                                          for c in u.you.ships):
                    self.sound("quest_complete", 0.5, 0.9)
                    self.did("genome")
            elif k == "pods":
                self.note(f"{e[2]} got out of the {e[1]}: they make for {e[3]}")
            elif k == "air":
                self.say(f"{e[1] / 60:.0f} minutes of air" if e[1] > 60 else f"{e[1]} seconds of air")
                self.sound("alarm", 0.3)
            elif k == "fetched":
                c = u.ship
                self.fade = 1.0
                self._home(f"A salvage tug follows your beacon and brings you to {e[1]}. " + self._what_now(c))
            elif k == "died":
                self.fade = 1.0
                c = u.ship
                self._home(f"The ship's gone, and all she carried. {e[1] or 'The dark'} had the better of you: you're "
                           "picked up, a little poorer. " +
                           self._what_now(c))
            elif k in ("docked", "landed"):
                self._park(True)
                self.sound("lever", 0.4, 0.7)
                if k == "docked":
                    p = u.places[e[1]]
                    self.say(p.name, 3.0)
                    self._bring()
                    self.course = None if self.course == ("place", p.id) else self.course
                    self.did("dock")
                else:
                    self.say(f"Down on {e[1]}", 3.0)
                    self.did("land")
                self.save()
            elif k == "tow":
                if not e[2]:
                    self.say("The dock has the helm", 2.5)
                self.sound("lever", 0.4, 0.55)
            elif self._sea_event(e):
                pass
            elif k == "settling":
                self.say("She's letting herself down. Push the controls to take her back", 3.0)
                self.sound("lever", 0.4, 0.55)
            elif k == "perched":
                sea = sc.perched is not None and sc.perched.sea
                self.say("Down on the deck" if sea else "Down on the asteroid", 3.0)
                self.sound("lever", 0.45, 0.7)
                self.did("perch")
                if not self.committed:
                    self.save()
            elif k == "housing":
                self.say(f"{e[1].capitalize()} has the helm", 2.5)
            elif k == "housed":
                self.say(f"In the hangar of {e[1]}", 3.0)
                self.sound("lever", 0.45, 0.7)
                self.did("housed")
                if not self.committed:
                    self.save()
            elif k == "unhousing":
                self.sound("engine_jet", 0.4, 0.8)
            elif k == "kept":
                self.say(e[1], 3.5)
                self.sound("ui_error", 0.3)
            elif k == "lifted":
                self.free = [0.0, 0.0]
                self.sound("lever", 0.35, 0.9)
            elif k == "aloft":
                self.say(f"The {u.ship.name} is away", 2.0)
            elif k == "cast":
                self.say(f"The {u.ship.name} is away", 2.0)
                self.free = [0.0, 0.0]
            elif k == "jump":
                pic.arrive(sc)
                self.land, self.grounds, self.fade = None, {}, 1.0
                self.say(u.systems[e[1]].name, 3.5)
                self.sound("warp_in", 0.5)
                self.did("systems", sum(s.seen for s in u.systems))
                if self.course and self.sc.auto is None:
                    self.go_there()
            elif k == "say":
                self.said(e[1], e[2])
            elif k == "contact":
                self.note("Reavers!" if sc.movers.get(e[1]) and sc.movers[e[1]].side == "reavers" else "Contact", False)
                self.sound("alarm", 0.35)
            elif k == "got":
                self.note(f"Taken aboard: {e[2]:.0f} t of {GOODS[e[1]][0].lower()}" if e[1] in
                          GOODS else "Taken aboard")
                self.sound("coin", 0.35)
            elif k == "mined":
                self.note(f"Mined: {GOODS[e[1]][0].lower()}, {u.ship.cargo.get(e[1], 0):.0f} t in the hold")
                self.did("mine")
            elif k == "full":
                self.note("The hold is full", False)
            elif k == "scanned":
                self.note(f"{e[2]}: surveyed. 300 credits")
                self.sound("discovery", 0.4)
                self.did("scan")
            elif k == "looked":
                m = sc.movers.get(e[1])
                what = ", ".join(f"{n:.0f} t {GOODS[g][0].lower()}" for g, n in e[2].items() if n > 0.5) or "nothing"
                self.note(f"{m.name if m else 'She'} carries {what}")
            elif k == "lodes":
                self._lodes(e[1], e[2])
            elif k == "nobody":
                self.note("It drifts off: there's no ship of yours near to take it", False)
            elif k == "sweep":
                self.note(f"{e[1]} signal{'s' * (e[1] != 1)} out there. See the map" if e[1] else "Nothing but stars")
                self.sound("chirp", 0.3)
            elif k == "found":
                self.said("", "")
                self.note(f"{e[2]}: {e[3]}")
                self.sound("discovery", 0.5)
                self.did("find")
                if self.course == ("find", e[1]):
                    self.course = None
            elif k == "there":
                self.say("Here we are")
                self.sound("ui_confirm", 0.3)
                if self.course and self.course[0] != "find" and self.course[0] != "place":
                    self.course = None
            elif k == "locked":
                self.note("Missile! Turn, and boost", False)
                self.sound("alarm", 0.4, 1.4)
            elif k == "paid":
                self.note(f"{e[1]}: {credits(e[2])} credits")
                self.sound("quest_complete", 0.4)
                self.did("job")

    def _lodes(self, k, some):
        """An asteroid's been scanned: what's in it."""
        has = {}
        for o in some:
            has[o.good] = has.get(o.good, 0.0) + o.left
        what = ", ".join(f"{n:.0f} t {GOODS[g][0].lower()}" for g, n in sorted(has.items(), key=lambda q: -q[1])
                         if n > 0.5)
        self.note(f"{k.size:.0f} metres of rock, {len(some)} lodes: {what}" if what else "Nothing left in this one")
        self.sound("discovery", 0.3)
        self.did("lodes")

    def _bring(self):
        """What jobs asked to have brought here is handed over."""
        for j in list(self.u.you.jobs):
            n = self.u.deliver(j)
            if n:
                self.note(f"Delivered: {n:.0f} t")

    @staticmethod
    def _what_now(c):
        return ("The harbour lends you a scout. She has no guns, and she isn't yours to sell." if c.lent else
                f"The {c.name} is waiting for you.")

    def _moved(self):
        """You're in another ship than you were."""
        self.pic.shapes.clear()
        self.seat = None
        self.lag, self.stride = None, False
        self.mode, self.deck, self.house = "fly", None, None

    def _bailed(self, e):
        _, kind, name, n, home, lost, by = e
        self._moved()
        self.fade, self.shake = 0.6 if lost else 0.0, 1.0 if lost else 0.0
        if self.state == "menu":
            self.shut()
        crew = f" {n} of your people make for {home}: they'll sign on again there." if n else ""
        if kind == "suit":
            self.view = "eyes"
            self.say(f"The {name} is gone" if lost else f"Out of the {name}", 3.0)
            self.note(f"You're in your suit. {self.press('f', 'F', 'USE')}: go aboard a ship that's near, or call for "
                      f"help.{crew}")
        else:
            self.say(f"The {name} is gone. This is your yacht: run" if lost else "Away in the yacht", 4.0)
            if not lost:
                self.note(f"The {name} waits here, with everybody aboard")
            if crew:
                self.note(crew.strip())
        self.did("bail")

    def _walks(self, name):
        """Out of the lock in a suit, for a look at her."""
        self._moved()
        self.view, m = "eyes", self.sc.walked
        self.walk.close()
        self.view = "eyes"
        if m is not None:
            self.walk.face(self.sc.rel(m.ship.at))
        self.sound("lever", 0.4, 0.7)
        self.say(f"Outside the {name}", 3.0)
        if m is not None and m.ship.body is not None and m.ship.height < 1000.0 and self.sc.moorings:
            return self.did("walk")
        self.note("Squeeze a grip by her hull to hold on, and pull yourself along" if self.helm.stage is not None else
                  f"Your jets hold you by her. {self.press('space', 'A', 'BOOST')}: kick off from her hull")
        self.did("walk")

    def _home(self, words):
        """You've lost the ship, and wake in a harbour."""
        self.pic.arrive(self.sc)
        self.land, self.grounds, self.mode, self.deck, self.house = None, {}, "fly", None, None
        self._park()
        self.reading, self.state = ["Picked up", words, None], "read"

    def _foot_events(self):
        L, u, pic = self.land, self.u, self.pic
        for e in L.take():
            k = e[0]
            if self._city_event(e) or self._mech_event(e) or self._body_event(e):
                continue
            if k == "shot":
                a, b, what = e[1], e[2], e[3]
                mine = what in O.GUNS
                if mine:
                    a = add(add(a, L.aim(), 0.5), add(mul(L.right(), 0.2), L.up, -0.18))
                    self.kick = 1.0
                    rumble.pulse(0.05, 0.2)
                c = (0.6, 0.9, 1.0) if mine else (1.0, 0.5, 0.25)
                way = sub(b, a)
                n = size(way)
                for i in range(max(1, int(min(n, 60) / 5))):
                    p = add(a, way, i / max(1, int(min(n, 60) / 5)))
                    pic.dirt.one(p, mul(unit(way), 90.0), c, 0.05, 0.09)
                pic.dirt.burst(b, 6, 3.0, (1.0, 0.8, 0.5), 0.05, 0.35)
                far = math.dist(a, L.p)
                self.sound({"scatter": "gunshot", "lance": "plasma_bolt", "marksman": "gunshot"}.get(what, "laser"),
                           0.3 / (1 + far / 30), 1.2 if what == "pistol" else 1.0,
                           at=None if mine else self.ashore(a))
                if mine and e[4]:
                    pic.quiet["mob", e[4]] = pic.time + 0.12
            elif k in ("loosed", "stopped", "spent"):
                self._in_the_way(e, self.ashore)
            elif k == "hit":
                self.hit, self.kill = 1.0, False
            elif k == "fell":
                self.hit, self.kill = 1.0, True
            elif k == "hurt":
                self.shake = 0.6
                self.sound("hurt", 0.4)
                rumble.pulse(0.15, 0.5)
            elif k == "died" and L.city is not None:
                self.building = None
            elif k == "died":
                self.fade = 1.0
                self.building = None
                self.reading, self.state = [
                    "You wake", "Somebody found you and carried you in. What you were carrying "
                    "is lighter than it was.", None
                ], "read"
            elif k in ("got", "full"):
                if k == "got":
                    self.note(f"+{e[2]:.0f} {O.ITEMS[e[1]][0].lower()}")
                    self.sound("pickup", 0.25, random.uniform(0.95, 1.1))
                else:
                    self.note("Your pack is full", False)
            elif k == "broke":
                pic.dirt.burst(e[1].p, 18, 4.0, (0.4, 0.36, 0.3), 0.12, 0.7)
                self.sound("rock_break", 0.4, at=self.ashore(e[1].p))
            elif k == "empty":
                self.sound("ui_error", 0.25)
                self.say("No cells left: make some at a bench, or buy them", 1.6)
            elif k == "money":
                self.note(f"+{credits(e[1])} credits")
                self.sound("coin", 0.4)
            elif k == "say":
                self.say(e[1])
            elif k == "lore":
                self.reading, self.state = [{"stone": "The stone", "tablet": "Carved here", "bones": "The bones"}[e[1]],
                                            e[2], f"{credits(e[3])} credits for a record of it"], "read"
                self.sound("discovery", 0.5)
                u.note("lore", e[1])
                self._pin()
                self.did("lore")
            elif k == "clue":
                self.reading[1] += f"\n\n{e[1]}."
                self.did("clue")
            elif k == "rescued":
                self.said(e[1], "I'd stopped expecting anybody. Thank you.")
                self.note(f"+{credits(e[2])} credits")
            elif k == "species":
                self.note(f"New to the book: {e[1].name}. {e[2]} credits")
                self.sound("discovery", 0.4)
                self.did("species")
            elif k == "scan":
                self.sound("chirp", 0.35, 1.3)
                pic.dirt.burst(add(L.p, L.up, 1.0), 60, 40.0, (0.3, 0.8, 1.0), 0.10, 0.7)
            elif k == "site":
                self.say(e[1].name, 3.0)
                self.sound("discovery", 0.35)
                self.did("site")
            elif k == "town":
                self.say(e[1].name, 3.0)
            elif k == "cleared":
                self.note(f"{e[1].name}: cleared")
                self.sound("quest_complete", 0.4)
            elif k == "dug":
                pic.dirt.burst(e[1], 14, 3.5, (0.4, 0.36, 0.3), 0.10, 0.6)
                self.sound("dig", 0.35, random.uniform(0.9, 1.1), at=self.ashore(e[1]))
                self.did("dug")
            elif k == "through":
                self.say("It opens out below. There's a way down: diggings of your own", 4.0)
                self.sound("rock_break", 0.5, 0.7)
                self.did("dug")
            elif k == "under":
                self.say(e[1].name, 3.0)
                self.did("cave")
            elif k == "fed":
                self.note(f"It takes it. {e[2] * 100:.0f}% yours")
            elif k == "tamed":
                self.say(f"The {e[1]['of']} is yours. Call it {e[1]['name']}", 4.0)
                self.sound("discovery", 0.5)
                self.did("tame")
            elif k == "beaten":
                self.note(f"{e[1]} has crept off to lick its wounds. It'll be back", False)
            elif k == "growl":
                m = L.mobs.get(e[1])
                self.sound("growl", 0.5, at=None if m is None else self.ashore(m))
            elif k == "alarm":
                self.sound("alarm", 0.25, 1.5)

    def _noises(self):
        s, L, on = self.loops, self.land, self.state in ("play", "menu", "read") and self.sc is not None
        if not s:
            return
        ship = self.sc.ship if on else None
        flying = on and self.mode in ("fly", "aboard") and not self.parked
        foot = on and self.mode == "foot"
        inside = on and self.mode in ("deck", "aboard", "raid")
        storm = L.weather() if foot else ("", 0.0)
        push = abs(ship.push[2]) if flying else 0.0
        racing = self.race.heat.me.going if on and self.mode == "race" and self.race.heat is not None else None
        want = {
            "engine": (0.10 + 0.22 * push +
                       (0.12 if ship.stride else 0)) if flying else
                      (0.10 + 0.22 * L.jetting + 0.12 * (L.speed > 1)) if foot and L.mech is not None else
                      0.12 if foot and L.riding and L.mount is None else
                      0.16 + 0.10 * min(1.5, racing / 160.0) if racing is not None else 0.0,
            "wind": (0.10 + 0.25 * storm[1]) * (1.0 - 0.9 * self.roofed) if foot and L.cave is None else 0.0,
            "rain": 0.3 * storm[1] * (1.0 - 0.8 * self.roofed) if storm[0] in ("rain", "acid") else 0.0,
            "hum": 0.10 if inside or flying else 0.0,
            "crowd": 0.10 if self.mode == "deck" and on else 0.0,
            "night": 0.12 * (1.0 - self.roofed) if foot and L.cave is None and L.sun(
                self.sc) < -0.05 and L.species else 0.0
        }
        for k, v in want.items():
            if s.get(k) is not None:
                s[k].volume = v
        if flying and s.get("engine") is not None:
            s["engine"].pitch = 0.40 + 0.25 * push + (0.35 if ship.stride else 0.0)
        elif foot and L.mech is not None and s.get("engine") is not None:
            s["engine"].pitch = 0.9 if L.jetting else 0.35 + 0.012 * L.speed
        elif racing is not None and s.get("engine") is not None:
            s["engine"].pitch = 0.45 + racing / 260.0 + (0.2 if self.race.heat.me.boosting else 0.0)

    # ------------------------------------------------------------------ the picture and what's written on it
    def draw_world(self, f):
        if self.wait and self.mode == "fly" and self.then is None:
            c = self.u.ship
            if ("aboard", c.kind, c.style) in self.pic.store.models:
                self.wait = ""
                self._aboard()
        look = self.pic.draw(f, self)
        self.seen = look
        return look

    def spot(self, f, p):
        """Where a place (from the eye) is on the screen: (x, y, whether it's ahead)."""
        return self.sights(f).spot(self.pic.look.view[:3, :3] @ np.asarray(p, float))

    def sights(self, f):
        return scene.sights(f, self.pic.look.fov)

    def pointer(self, dl, f, p, label, colour, k, edge=True, sizes=7.0):
        """A mark over a place (from the eye), at the edge of the screen if it's out of view."""
        x, y, ok = self.spot(f, p)
        S = self.sights(f)
        if not S.seen(x, y, ok, 46 * k):
            if not edge:
                return
            x, y, _, _ = S.pin(x, y, 46 * k)
        s = sizes * k
        dl.add_quad((x, y - s), (x + s, y), (x, y + s), (x - s, y), hud.col(colour, 0.95), 2.0)
        hud.text(dl, (x, y + s + 9 * k), colour, label, 12 * k, centre=True, alpha=0.9)

    def low(self, k):
        """Where what's in the picture's lower left corner begins."""
        return self.shape[0] * 0.38 if self.ctl.touch else 16 * k + (self.shape[0] * LOW if self.helm.stage else 0.0)

    def right(self, k):
        """The same in the lower right corner: where it ends."""
        return self.shape[0] - 16 * k - (self.shape[0] * LOW if self.helm.stage is not None else 0.0)

    def over(self, k):
        """(from the left, from the top): where what's in the upper right corner ends, and where it begins."""
        w, h = self.shape
        return (w - 16 * k - w * TOP[0], h * TOP[1]) if self.helm.stage is not None else (w - 16 * k, 0.0)

    def top(self, k):
        """(from the left, from the top): what's in the upper left corner begins there."""
        w, h = self.shape
        return (16 * k + w * TOP[0], h * TOP[1]) if self.helm.stage is not None else (16 * k, 0.0)

    def bar(self, dl, x, y, w, v, colour, label, k):
        hud.text(dl, (x, y - 2 * k), DIM, label, 11.5 * k)
        x0 = x + 52 * k
        dl.add_rect_filled((x0, y + 2 * k), (x0 + w, y + 9 * k), hud.col((0, 0, 0), 0.5), 3)
        dl.add_rect_filled((x0, y + 2 * k), (x0 + w * max(0.0, min(1.0, v)), y + 9 * k),
                           hud.col(RED if v < 0.25 else colour, 0.95), 3)

    def hud(self, f):
        """What's written over the picture (in an ImGui frame)."""
        self.shape = f.width, f.height
        dl = imgui.get_background_draw_list()
        self.helm.page(dl)
        self.arm.frame()
        w, h = f.width, f.height
        k = max(0.8, min(2.4, min(w, h) / 620)) * (1.12 if self.helm.stage is not None else 1.0)
        if self.black > 0 or self.fade > 0:
            dl.add_rect_filled((0, 0), (w, h), hud.col((2, 4, 8), max(self.black, self.fade)))
            if self.wait and self.black > 0.5:
                hud.text(dl, (w / 2, h / 2), WHITE, self.wait, 18 * k, centre=True)
        if self.state != "play":
            return
        if self.trip is not None:  # (in a pod: there's only the view)
            hud.text(dl, (w / 2, h - 26 * k), DIM, f"{self.press('e', 'E', 'USE')}: be there", 13 * k, centre=True)
            self._hud_words(dl, f, k)
            return
        if self.hide.building:
            self.hide.hud(f)
            self._hud_words(dl, f, k)
            return
        if self.mode == "fly":
            self._hud_fly(dl, f, k)
        elif self.mode == "foot":
            self._hud_foot(dl, f, k)
        elif self.mode == "raid":
            self._hud_raid(dl, f, k)
        elif self.mode == "race":
            self._hud_race(dl, f, k)
        else:
            self._hud_deck(dl, f, k)
        self._hud_mutiny(dl, f, k)
        if self.mates is not None:
            self.mates.hud(dl, f, k)
        self._hud_words(dl, f, k)
        if self.near is None and (text := self.kit.label()):
            self.prompt(dl, text, k)
        self._buttons(dl, k)
        if self.helm.stage is None:
            self.ctl.hint(f, "Click to play  -  Esc for the menu")

    def _hud_words(self, dl, f, k):
        w, h, u = f.width, f.height, self.u
        racing = self.mode == "race"  # (its own things are there)
        j = None if racing else self.tale.job(u) or (u.you.jobs[0] if u.you.jobs else None)
        left, down = self.top(k)
        y, said = down + (270 if racing else 54) * k, min(480 * k, w * 0.64) / 2
        wide = min(330 * k, w / 2 - (said if self.helm.stage is None else 60 * k) - left - 14 * k)
        if not racing:
            hud.text(dl, (left, down + 12 * k), GOLD, f"{credits(u.you.money)} cr", 16 * k)
            hud.text(dl, (left, down + 32 * k), DIM, f"{u.system.name}  /  {self.where()}", 12 * k)
        if self.goal and not racing:
            hud.text(dl, (left, y), GOLD, self.goal, 13 * k)
            y += 20 * k
        if j:
            g = j["goal"]
            hud.text(dl, (left, y), WHITE, j["title"] + (f"  {g['got']:.0f}/{g['n']:.0f}" if g["n"] > 1 else ""),
                     14 * k)
            for s in hud.wrapped(j["text"], wide, 12 * k)[:4]:
                y += 16 * k
                hud.text(dl, (left, y), DIM, s, 12 * k)
            y += 22 * k
        for text, t, good in self.news:
            hud.text(dl, (left, y), GREEN if good else RED, text, 13 * k, alpha=min(1.0, t))
            y += 17 * k
        if self.msg_t > 0:
            high = 0.27 if self.helm.stage is None else 0.05  # (over what's in the corners)
            hud.text(dl, (w / 2, h * high), GOLD, self.msg, 21 * k, centre=True, alpha=min(1.0, self.msg_t * 2))
        if self.line and self.line[1]:
            who, text, t = self.line
            rows = hud.wrapped(text, min(460 * k, w * 0.6), 14 * k)
            # (at the top: the ship's, or you are, below)
            y, wide = (46 if w > 800 * k else 172) * k, said
            if self.ctl.touch:
                y = max(y, (170 if self.mode == "fly" else 112) * k)
            y = max(y, awards.room(h) + 26 * k)
            if self.helm.stage is not None:              # (in a headset: under what a key would do, not overhead)
                y = h * self.line_at() + 42 * k
            dl.add_rect_filled((w / 2 - wide, y - 24 * k), (w / 2 + wide, y + len(rows) * 18 * k + 2 * k),
                               hud.col((6, 12, 20), 0.62 * min(1.0, t)), 8)
            hud.text(dl, (w / 2, y - 11 * k), BLUE, who, 13 * k, centre=True, alpha=min(1.0, t))
            for r in rows:
                hud.text(dl, (w / 2, y + 8 * k), WHITE, r, 14 * k, centre=True, alpha=min(1.0, t))
                y += 18 * k
        if self.t < 60 and not self.ctl.touch and u.time < 1100 and w > 900 * k * 0.8:
            kind = "deck" if self.mode in ("deck", "aboard") else self.mode
            if kind == "fly" and (self.sc.suited or self.sc.podded):
                kind = ("base" if self.hide.weighs else "suit") if self.sc.suited else "pod"
            if self.hide.building:
                return
            if kind == "fly" and self.sc.manned:
                kind = "gun"
            if self.mech_on() is not None:
                kind = "car" if self.mech_on()["kind"] == "car" else "mech"
                if self.mech_on()["kind"] in citycars.CARS:
                    kind = "hover" if self.mech_on()["kind"] in citycars.HOVER else "wheels"
            may = {"mech": self.can_mech, "race": self.can_race}.get(kind, self.can_here)
            tips = "   ".join(f"{b}: {what}" for b, what in HELP[kind] if may(what))
            if self.ctl.pads.active:
                tips = "   ".join(f"{b}: {what.lower()}" for b, what in self.ctl.pads.help()[:7])
            tips = self.helm.tips() or tips
            hud.text(dl, (w / 2, h - 14 * k if not self.helm.live else h * 0.07), DIM, tips, 12 * k, centre=True)

    def line_at(self):
        """How far down what a key would do is, in a headset: under what's aimed at, and clear of a ship's screens."""
        return 0.40 if self.helm.live else LINE

    def can_here(self, what):
        """Whether a key's any use, with what the voyage leaves out and the ship you've got: what HELP says it does."""
        u = self.u
        if what == "drones":
            return bool(u.ship.bays and (u.allows("drones") or u.ship.drones))
        if what == "cut rock":
            return self.stones.tool() is not None or self.stones.rock is None and not self.sc.ship.deep
        needs = {"aim for engines": "boarding", "your ship fires": "bombardment"}.get(what)
        return needs is None or u.allows(needs)

    def prompt(self, dl, text, k, colour=WHITE):
        """What a key would do now, along the bottom."""
        size = 15 * k
        tw = imgui.calc_text_size(text)[0] * size / max(1.0, imgui.get_font_size())
        x, y = self.shape[0] / 2, self.shape[1] * (
            self.line_at() if self.helm.stage else 0.90 if not self.ctl.touch else 0.76)
        dl.add_rect_filled((x - tw / 2 - 12 * k, y - 13 * k), (x + tw / 2 + 12 * k, y + 13 * k),
                           hud.col((6, 12, 20), 0.6), 7)
        hud.text(dl, (x, y), colour, text, size, centre=True)

    def plate(self, dl, x0, y0, x1, y1, k):
        """In a headset: something dark behind what's read off the glass, for the dash may be bright there."""
        if self.helm.stage is not None:
            dl.add_rect_filled((x0 - 8 * k, y0), (x1 + 8 * k, y1), hud.col((6, 12, 20), 0.72), 7 * k)

    def _hud_fly(self, dl, f, k):
        w, h, sc, s, E = f.width, f.height, self.sc, self.sc.ship, self.pic.E
        y = h - 78 * k
        x = self.low(k)
        if self.ctl.touch:
            y = h * 0.02 + 6 * k
        live, gap, b = self.helm.live, 15 * k, k
        if live:                                         # (on the ship's own screens, in a headset)
            x0, y0, x1, y1 = live[0]
            tall = y1 - y0 > 300
            x, y, gap, b = (x0 + 60, y0 + 226, 32, 1.6) if tall else (x0 + 240, y0 + 26, 32, 1.25)
        else:
            self.plate(dl, x, y - 10 * k, x + 176 * k, y + 62 * k, k)
        for label, v, c in (("Shield", sc.shield, BLUE), ("Hull", sc.hull, (120, 230, 190)), ("Guns", sc.energy, GOLD),
                            ("Boost", s.juice, (230, 170, 255))):
            self.bar(dl, x, y, 120 * k if not live else x1 - x - 52 * b - 16, v, c, label, b)
            y += gap
        c = self.u.ship
        room = c.room
        x1 = self.right(k)
        speed = s.stride or size(s.vel)
        lines = [(f"{far_words(speed)}/s", 22 * k, WHITE)]
        if sc.space.wall:
            lines.append((f"{far_words(max(0.0, sc.space.wall - size(s.at)))} off the ground", 12 * k, DIM))
        elif s.body is not None and s.height < 5.0e6 or self.parked:
            under = max(0.0, s.height - self.under())
            if sc.moorings and sc.dry:
                lines.append((f"{far_words(max(0.0, -s.height))} under the sea, and dry", 12 * k, DIM))
            elif s.deep:
                lines.append((f"{far_words(s.deep)} deep, {far_words(under)} off the bottom", 12 * k, DIM))
                lines.append((f"No faster than {ds.sea_pace(s.deep):.0f} m/s down here", 11 * k, DIM))
            else:
                over = "over the water" if s.sea is not None and s.below == s.sea and s.height < 3000 else "up"
                lines.append((f"{s.body.name}, {far_words(under)} {over}", 12 * k, DIM))
                if over != "up" and size(s.vel) > ds.SPLASH and s.height < 1200:
                    lines.append((f"Go in under {ds.SPLASH:.0f} m/s", 12 * k, RED))
        if sc.suited:
            t = max(0, int(sc.air))
            lines.append((f"Air {t // 60}:{t % 60:02}", 16 * k, RED if t < 120 else GREEN))
        else:
            lines.append((f"Hold {c.load + self.u.held():.0f}/{room:.0f} t    Missiles {c.missiles}", 12 * k, DIM))
        out = sc.out_drones(0)
        if out or sc.drones_out and c.drones:
            busy = sum(m.mode not in ("near", "home", "back") for m in out)
            lines.append((f"Drones {len(out)} out, {busy} at work", 12 * k, GREEN))
        mine = [m for m in sc.movers.values() if m.craft]
        if mine:
            busy = sum(m.mode == "fight" for m in mine)
            lines.append((f"{len(mine)} with you" + f", {busy} fighting" * bool(busy), 12 * k, GREEN))
        lines += [(text, big * k, colour) for text, big, colour in self._lines_giant()]
        if sc.low:
            lines.append(("Aiming for engines", 12 * k, GOLD))
        wait = sc.gift_wait()
        if wait is not None:
            t, on = prototypes.GIFTS[prototypes.gift(c.kind)][0], sc.in_use()
            how = "hold Scan, press Missile" if self.ctl.pads.active else self.press("y", "Y", "ready")
            how = f"{on:.0f} s" if on else f"in {wait:.0f} s" if wait >= 1 else "at the gun" if sc.manned else how
            lines.append((f"{t}: {how}", 12 * k, BLUE if on or sc.manned else DIM if wait >= 1 else GREEN))
        for words, c_ in self._flag_lines():
            lines.append((words, 12 * k, {"gold": GOLD, "green": GREEN}[c_]))
        if sc.building:
            p = self.u.places[self.u.ship.builds]
            lines.append((f"{p.name}: {p.built * 100:.0f}%" + {
                "far": ", go back to it", "short": ", out of supplies", "on": ""}[sc.building], 13 * k,
                GREEN if sc.building == "on" else GOLD))
        for words, c_ in self._toil_lines() + self._world_lines():
            lines.append((words, 13 * k, {"red": RED, "gold": GOLD, "green": GREEN}[c_]))
        if s.stride or self.stride:
            lines.append(("Stride drive", 13 * k, BLUE))
        elif not s.assist:
            lines.append(("Assist off", 13 * k, GOLD))
        if sc.auto:
            lines.append((f"Autopilot: {'holding' if sc.auto[0] == 'hold' else self.course_name() or sc.auto[0]}",
                          13 * k, GREEN))
        y = h - (27 + 17 * len(lines)) * k if not self.ctl.touch else 18 * k
        if self.ctl.touch:  # (clear of the buttons)
            x1 = self.btn["h"].rect()[0] - 10 * k
        broad = [imgui.calc_text_size(text)[0] * sz / max(1.0, imgui.get_font_size()) for text, sz, _ in lines]
        if live:
            x0, y0, x1, y1 = live[1]
            z = min(2.2, (y1 - y0 - 20) / (17 * len(lines) + 12), (x1 - x0 - 36) / (max(broad) / k))
            y = y0 + (y1 - y0 - (17 * len(lines) - 6) * z) / 2 + 10 * z
            for (text, sz, col), tw in zip(lines, broad):    # (to the right: the wheel's before the other side)
                hud.text(dl, (x1 - 18 - tw / k * z, y - (8 * z if sz > 20 * k else 0)), col, text, sz / k * z)
                y += 17 * z
            lines = []
        else:
            self.plate(dl, x1 - max(broad), y - 22 * k, x1, y + (17 * len(lines) - 4) * k, k)
        for (text, sz, col), tw in zip(lines, broad):
            hud.text(dl, (x1 - tw, y - (8 * k if sz > 20 * k else 0)), col, text, sz)
            y += 17 * k
        if self.parked:
            p = self.u.places.get(self.u.you.place)
            go, out = self.press("r", "R", "UP"), self.press("f", "F", "USE")
            big = p is not None and p.dock
            leave = f"{out}: get out      " if self.sea_over() <= 2.5 else ""
            if self.helm.fly:
                leave += "Stand up: walk about her      "
            elif not self.ctl.touch and not self.ctl.pads.active:
                leave += "U: stand up      "
            self.prompt(
                dl, f"{go}: {'cast off' if big else 'take off'}      {leave}"
                f"{self._ahead_words()}"
                f"{self.press('tab', 'Tab', 'MENU')}: {'the market, jobs and yard' if p else 'pages'}", k)
            return
        if sc.rising is not None:                        # (nothing's to be asked of her yet)
            self._places(dl, f, k)
            return
        if sc.perched is not None:
            up, out, rooms = self.press("r", "R", "UP"), self.press("f", "F", "USE"), ""
            if self.helm.fly:
                rooms = "Stand up: walk about her"
            elif not self.ctl.touch and not self.ctl.pads.active:
                rooms = "U: stand up"
            self._places(dl, f, k)
            go, step = ("leave the hangar", "step out") if sc.housed is not None else ("lift off", "step outside")
            self.prompt(dl, f"{up}: {go}      {out}: {step}      {rooms}", k)
            return
        self._places(dl, f, k)
        # where the nose points, and where the stick is
        ahead = add(mul(unit(sc.gun) if sc.manned else s.ahead, 5000.0), E, -1.0)
        cx, cy, ok = self.spot(f, ahead)
        if ok:
            hud.crosshair(dl, (cx, cy), "cross", 5 * k, size=7 * k)
            hud.hit_marker(dl, (cx, cy), self.hit, self.kill, 12 * k)
            r = 70 * k
            ax, ay = self.aim
            if math.hypot(ax, ay) > 0.03:
                dl.add_line((cx, cy), (cx + ax * r, cy + ay * r), hud.col(BLUE, 0.45), 1.5)
                dl.add_circle((cx + ax * r, cy + ay * r), 5 * k, hud.col(BLUE, 0.9), 16, 1.5)
        v = s.vel
        if size(v) > 12 and dot(unit(v), s.ahead) < 0.997:  # and where she's really going
            x, y, ok = self.spot(f, mul(unit(v), 5000.0))
            if ok:
                dl.add_circle((x, y), 6 * k, hud.col(GREEN, 0.8), 16, 1.5)
                dl.add_line((x - 11 * k, y), (x - 6 * k, y), hud.col(GREEN, 0.8), 1.5)
                dl.add_line((x + 6 * k, y), (x + 11 * k, y), hud.col(GREEN, 0.8), 1.5)
        if sc.scanning > 0:
            hud.bar(dl, (w / 2 - 80 * k, h * 0.60, w / 2 + 80 * k, h * 0.60 + 8 * k), sc.scanning,
                    colour=(90, 200, 255))
            hud.text(dl, (w / 2, h * 0.60 - 12 * k), BLUE, "Scanning", 12 * k, centre=True)
        if sc.podded and self._hud_pod(dl, f, k):
            return
        if sc.suited and (got := self.hide.before()) is not None:
            return self.prompt(dl, f"{self.press('f', 'F', 'USE')}: {got[0]}", k)
        if self.hide.weighs:
            return
        near = next((p for p in sc.near if (p.dock or p.kind == "town") and size(sc.rel(p.at)) < 60000), None)
        carrier, m = sc.lands_on(), sc.boards()
        if sc.demand is not None:
            self.prompt(dl, f"Your ship or your life: {sc.demand[1]:.0f} s      {self.press('f', 'F', 'USE')}"
                        f"{'' if self.t < self.sure else ' twice'}: hand her over", k)
        elif (up := sc.left_at()) is not None:
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: go up to {up.name}", k)
        elif m is not None:
            what = f"{'claim' if m.empty and not sc.suited else 'go aboard'} the {ds.called(m.kind)}"
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: {what}", k)
        elif sc.boardable(sc.movers.get(sc.target)) == "":
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: send the marines over ({len(sc.marines())})      "
                        f"{self.along_key()}: go with them", k)
        elif words := self._world_use(True) or self._toil_use(True):
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: {words}", k)
        elif (p := sc.ruin_near()) is not None and p.id != self.u.ship.builds:
            what = "build up the ruins of" if p.kind == "ruin" else "go on with"
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: {what} {p.name}", k)
        elif sc.suited and (near is None or size(sc.rel(near.at)) > 6000 or not near.dock):
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: call to be picked up", k)
        elif carrier is not None:
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: go aboard the {carrier.name}", k)
        elif self._hangar_here()[1] is not None:
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: into the hangar", k)
        elif (rock := self._rock_below()) is not None:
            what = f"the deck of {sc.base_on(rock).name}" if rock.sea else "the asteroid"
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: land on {what}", k)
        elif near is not None and not sc.combat and not s.stride and not sc.auto and sc.tow is None:
            what = "land at" if near.kind == "town" else "be brought in to" if sc.asked == near.id else "ask to dock at"
            self.prompt(dl, f"{self.press('f', 'F', 'USE')}: {what} {near.name}", k)

    def _takeable(self, dl, m, x, y, k):
        """Under a big target: her engines, and what keeps your marines from going, or how they're doing."""
        sc, r = self.sc, self.sc.raid
        why = sc.boardable(m)
        if why is None:
            return
        if not m.fort:
            hud.bar(dl, (x - 30 * k, y + 28 * k, x + 30 * k, y + 31 * k), 0.0 if m.out else m.engine,
                    colour=(255, 200, 90), rounding=1)
        if r is not None and r.id == m.id:
            why = {"away": "Pods on their way", "breach": f"Cutting in: {max(0.0, r.left):.0f} s"}.get(
                r.state, f"Aboard: {len(r.men)} of yours, {len(r.foes)} of theirs")
        elif not (sc.low or m.fort) or not sc.marines():
            return
        hud.text(dl, (x, y + 40 * k), GOLD, why or "Ready to board", 12 * k, centre=True)

    def _places(self, dl, f, k):
        """What's about, in flight: harbours, gates, worlds, ships and where you're going."""
        sc, u, E = self.sc, self.u, self.pic.E
        flat = lambda at: sub(sc.rel(at), E)  # noqa: E731
        goal = self._aim_of_it()
        self.contacts = sc.contacts()
        if self.mates is not None:
            self.mates.rename(self.contacts)
        shown = []

        def mark(p, label, colour, **more):
            x, y, ok = self.spot(f, p)
            if ok and any(abs(x - a) < 70 * k and abs(y - b) < 24 * k for a, b in shown):
                return
            if ok:
                shown.append((x, y))
            self.pointer(dl, f, p, label, colour, k, **more)

        if goal is not None:
            shown.append(self._objective(dl, f, k, sub(goal[1], E), goal[0]))
        for j in u.you.jobs[:6]:
            to = self.goal_of(j)
            at = self.course_at(to) if to and to != self.course else None
            if at is not None and (goal is None or size(sub(sc.rel(at), goal[1])) > 1.0):  # (that's marked already)
                p = flat(at)
                mark(p, f"{j['title'][:26]}  {far_words(size(p))}", (255, 180, 90), edge=j.get("tale", False), sizes=6)
        self._marked(dl, f, k, shown)
        for p in sorted(u.spots(), key=lambda p: size(sc.rel(p.at))):
            q = flat(p.at)
            far = size(q)
            if p.kind == "town" and (far > 4.0e6 or dot(q, sub(q, flat(self._middle(p)))) > 0):
                continue
            if far < 5.0e8 and len(shown) < 14:
                c = cosmos_radar.COLOURS[sc.stands(p.owner, False)]
                name = f"Gate to {u.systems[p.to].name}" if p.kind == "gate" else p.name
                mark(q, f"{name}  {far_words(far)}", c, edge=False, sizes=4)
        for at, name, by in sc.bases():
            if not self.hide.near:
                q = flat(at)
                whose = f", of {by}" if by else ""
                mark(q, f"{name.capitalize()}{whose}  {far_words(size(q))}", GREEN, edge=size(q) < 5e4, sizes=6)
        for d in sc.signals():
            mark(flat(d.at), f"{d.name}  {far_words(size(sc.rel(d.at)))}", (220, 160, 255), edge=False, sizes=5)
        for i, b in enumerate(u.system.bodies):
            q = flat(sc.space.bodies[i + 1].at)
            if sc.ship.body is not sc.space.bodies[i + 1] and len(shown) < 18:
                mark(q, b["name"], (150, 165, 175), edge=False, sizes=3)
        if not u.allows("radar"):
            return
        self._boxes(dl, f, k, shown)
        if not sc.suited:
            self._radar(dl, f, k)

    def _marked(self, dl, f, k, shown):
        """Round your target: how it's doing, and where to shoot to hit it."""
        sc, E = self.sc, self.pic.E
        t = sc.movers.get(sc.target)
        self.kept = None
        if t is None or t.side != "you" and sc.unseen(t.id, size(sc.rel(t.ship.at))):
            return
        p = sub(sc.rel(t.ship.at), E)
        far = size(p)
        colour = cosmos_radar.COLOURS[sc.stand_of(t)]
        self._toward(dl, f, k, p, colour, 82 * k)
        x, y, ok = self.spot(f, p)
        if not self.sights(f).seen(x, y, ok):
            self.kept = self._tagged(dl, f, k, p, t.name, colour)
            return
        r = max(14 * k, t.long / far * self.sights(f).per * 0.64)
        for a in (-1, 1):
            for b in (-1, 1):
                q = x + a * r, y + b * r
                dl.add_line(q, (q[0] - a * 9 * k, q[1]), hud.col(colour), 2.0)
                dl.add_line(q, (q[0], q[1] - b * 9 * k), hud.col(colour), 2.0)
        shown.append((x, y + r))
        hud.text(dl, (x, y + r + 10 * k), colour, f"{t.name}, {ds.called(t.kind)}  {far_words(far)}", 12 * k,
                 centre=True)
        hud.bar(dl, (x - 30 * k, y + r + 18 * k, x + 30 * k, y + r + 21 * k), t.shield / max(1.0, t.spec["shield"]),
                colour=(110, 180, 255), rounding=1)
        hud.bar(dl, (x - 30 * k, y + r + 23 * k, x + 30 * k, y + r + 26 * k), t.hull / t.spec["hull"],
                colour=(120, 230, 190), rounding=1)
        self._takeable(dl, t, x, y + r, k)
        if sc._foe(t) and far < 6000:
            gun = skirmish.GUNS[sc.ship.spec["size"]]
            x, y, ok = self.spot(f, sub(sc.lead(t, gun[2]), E))
            if ok:
                dl.add_circle((x, y), 8 * k, hud.col(GOLD, 0.95), 20, 2.0)

    def _middle(self, p):
        return self.sc.space.bodies[p.body + 1].at

    def _hud_body(self, dl, f, k):
        """How you are yourself, and what's in your hands."""
        h, L = f.height, self.land
        g = L.f
        y = h - 92 * k if not self.ctl.touch else 6 * k
        x = self.low(k)
        rows = self.body_bars() + [("Suit", g["suit"], GOLD), ("Jets", g["jet"], (230, 170, 255))]
        if cosmos_cyber.Y.airless(self.u):
            rows.pop(-2)
        if L.armoured:
            rows.insert(1, ("Plates", g["armour"]["plate"], (200, 214, 224)))
            y -= 15 * k if not self.ctl.touch else 0
        for label, v, c in rows:
            self.bar(dl, x, y, 120 * k, v, c, label, k)
            y += 15 * k
        name = "Cutter" if self.acts.get("dig") else self.bag.name()
        text = f"{name}   {self.u.you.pack.get('cell', 0)} cells" if not self.building else \
            f"{O.PIECES[self.building][0]}:  " + "  ".join(f"{self.u.you.pack.get(i, 0)}/{n} {O.ITEMS[i][0].lower()}"
                                                          for i, n in O.PIECES[self.building][1].items())
        tw = imgui.calc_text_size(text)[0] * 15 * k / max(1.0, imgui.get_font_size())
        right, yy = self.right(k), h - 40 * k
        if self.ctl.touch:  # (clear of the buttons)
            right, yy = self.btn["h"].rect()[0] - 10 * k, 14 * k
        hud.text(dl, (right - tw, yy), WHITE, text, 15 * k)

    def _hud_foot(self, dl, f, k):
        w, h, L = f.width, f.height, self.land
        self._hud_support(dl, f, k)
        self._hud_city(dl, f, k)
        right, yy = self.right(k), h - 40 * k
        if L.mech is not None:
            self._hud_mech(dl, f, k)
            right, yy = self.over(k)
            yy += 14 * k
        else:
            self._hud_body(dl, f, k)
        if self.ctl.touch:  # (clear of the buttons)
            right, yy = self.btn["h"].rect()[0] - 10 * k, 14 * k
        storm, hard = L.weather()
        note = f"{storm} storm" if hard > 0.3 else ""
        if self.roofed > 0.5:
            note = "underground"
        elif L.sheltered and L.mech is None and L.city is None:
            note = "sheltered"
        elif L.cave is not None:
            note = "underground"
        elif L.harsh() > 0.6 and not note:
            note = "hard on the suit"
        tw = imgui.calc_text_size(note)[0] * 12 * k / max(1.0, imgui.get_font_size())
        hud.text(dl, (right - tw, yy + 18 * k), DIM, note, 12 * k)
        b = self.pic.pv.body if self.pic.pv else None
        for kind, name, p, far in L.markers()[:9]:
            if b is None or self.pic.on is None:
                break
            T, eye, _ = self.pic.on
            q = tuple(T[:3, :3] @ (np.asarray(p, float) + np.asarray(L.up) * 2.0 - eye))
            c = {"ship": GREEN, "mech": GREEN, "job": (255, 180, 90), "town": BLUE, "base": (210, 190, 255),
                 "skiff": GREEN}.get(kind, DIM)
            if far > 12 and (far < 9000 or kind in ("job", "ship", "town")):
                self.pointer(dl, f, q, f"{name[:26]}  {far_words(far)}", c, k, edge=kind in ("job", "ship"), sizes=5)
        cx, cy, ok = self.reins.sight(f) or (*scene.middle(w, h), True)
        if ok:
            hud.crosshair(dl, (cx, cy), "dot" if self.view != "eyes" else "cross", 5 * k + 6 * k * self.kick,
                          size=6 * k)
            hud.hit_marker(dl, (cx, cy), self.hit, self.kill, 11 * k)
        t = self.near
        if self.building:
            b, q = self._aimed()
            why = L.fits(b, q) if q else "Look at your base"
            self.prompt(
                dl, why or f"{self.press('@a', 'Left button', 'FIRE')}: put it here      wheel: another piece      "
                f"{self.press('r', 'R', 'GUN')}: turn it      {self.press('b', 'B', 'BUILD')}: done", k,
                WHITE if not why else RED)
        elif L.mech is not None:
            pass
        elif L.riding:
            self.prompt(dl, f"{self.press('e', 'E', 'USE')}: get off", k, DIM)
        elif t is not None:
            verb = {"door": "go in", "folk": "talk to", "ship": "board", "bed": "sleep", "skiff": "ride",
                    "mouth": "go down into", "fallen": "make a base of"}
            if t != "ship" and t.more.get("roof"):
                verb["door"] = "take"
            if t != "ship" and t.kind == "mech" and t.name.startswith("leave"):
                self.prompt(dl, t.name[0].upper() + t.name[1:], k, DIM)
                return
            text = f"board the {self.u.ship.name}" if t == "ship" else f"{verb.get(t.kind, '')} {t.name}".strip()
            self.prompt(dl, f"{self.press('e', 'E', 'USE')}: {text}", k)

    def _hud_deck(self, dl, f, k):
        w, h, t = f.width, f.height, self.near
        if self.view == "eyes":
            dl.add_circle_filled(scene.middle(w, h), 2 * k, hud.col(WHITE, 0.6))
        if self.seat is not None:
            self.prompt(dl, f"{self.press('e', 'E', 'USE')}: get up", k)
            return
        held = self._arc_prompt()
        if held is not None:
            self.prompt(dl, held[0], k, RED if held[1] else WHITE)
            return
        if t is None:
            d = self.deck
            r = next((r for r in d.inn.rooms if r.x0 <= d.at[0] <= r.x1 and r.z0 <= d.at[1] <= r.z1), None)
            if r is not None:
                hud.text(dl, (self.right(k) - 94 * k, h - 24 * k), DIM, r.name.capitalize(), 13 * k)
            return
        jobs = {
            "goods": "goods", "missions": "work", "ships": "ships and fittings", "crafting": "the bench",
            "healing": "the medic", "arms": "arms", "bar": "the bar", "alley": "no sign, no questions"
        }
        words = self._city_words(t) or self._arc_words(t) or self._flag_words(t)
        if words is not None:
            text = words
        elif t == "ship":
            text = f"board the {self.u.ship.name}"
        elif t == "rock":
            text = "go down to the rock, in your suit"
        elif t == "out":
            text = "go out"
        elif t == "space":
            text = "go out for a spacewalk"
        elif isinstance(t, O.Folk):
            text = f"talk to {t.name}" + (f" ({jobs[t.what]})" if t.what in jobs else "")
        else:
            text = "take the helm" if getattr(
                t, "what", "") == "helm" else {"bed": "sleep", "console": "look at the charts"}.get(t.kind, "sit down")
        self.prompt(dl, f"{self.press('e', 'E', 'USE')}: {text}", k)

    def _buttons(self, dl, k):
        if not self.ctl.touch or self.state != "play":
            return
        kind = "deck" if self.mode in ("deck", "aboard") else "mech" if self.mech_on() is not None else self.mode
        for n, label in NAMES[kind].items():
            if kind in ("foot", "mech") and n == "k" and not self.land.yours_over():
                continue
            if kind == "mech":
                what = self.land.mech["kind"]
                if n == "f" and what != "builder" or n == "c" and not self.can_mech("jets") or \
                        n == "g" and what == "tank":
                    continue
                if n == "g" and what == "builder":
                    label = "NEXT"
                elif n == "b" and what == "builder":
                    continue
            if kind == "race" and n == "d" and self.can_race("handbrake"):
                label = "DRIFT"
            elif kind == "race" and not self.can_race(label.lower()):
                continue
            if kind == "deck" and n == "a" and not (self.mode == "aboard" and self.sc.may_face()):
                continue
            if kind == "fly" and n == "k" and (self.can_go_along() or self.sc.may_join()):
                label = "GO TOO"
            elif kind == "fly" and n == "k" and not self.u.ship.drones or n == "l" and self.sc.gift_wait() is None and \
                    self.u.ship.kind != prometheus.KIND:
                continue
            if n == "i" and kind != "fly" and self.near is None and not (kind == "foot" and self.land.riding):
                continue
            if label == "CROUCH":
                if not self.ducks:
                    continue
                label = "UP" if posture.crouched(self.gl) else label
            if n == "m":  # (it's drawn as what it is)
                continue
            b = self.btn[n]
            x0, y0, x1, y1 = b.rect()
            p, r = ((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.44
            c = (130, 50, 40) if label == "FIRE" else (20, 44, 66)
            dl.add_circle_filled(p, r, hud.col(c, 0.85 if b.held else 0.5))
            hud.text(dl, p, WHITE, label, min(14 * k, r * (0.60 if len(label) < 5 else 0.46)), centre=True)
        x0, y0, x1, y1 = self.stick.rect()
        sx, sy = self.stick.value
        c, r = self.stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6), self.stick.radius_px
        dl.add_circle(c, r, hud.col(WHITE, 0.3), 32, 2.0)
        dl.add_circle_filled((c[0] + sx * r, c[1] + sy * r), r * 0.36, hud.col(WHITE, 0.4))


def L_out(game, v):
    """A direction of the planet's own axes, in the chart's."""
    return game.sc.space.bodies[game.land.body + 1].outside(v)


class _Frame:
    """The shape of a picture, before there is one."""
    width, height, aspect = 1280, 720, 16 / 9


def options(game):
    """The boxes to tick, for a title or the options page."""
    _, game.speak = imgui.checkbox("People talk aloud", game.speak)
    _, game.steady = imgui.slider_float("Look speed", game.steady, 0.3, 2.5, "%.1f")
    sizes = (0, *texel_screen.SIZES)
    names = ["As things are"] + [f"Texels, {n}" + {96: " (chunky)", 640: " (finest)"}.get(n, "") for n in sizes[1:]]
    k = sizes.index(game.texels) if game.texels in sizes else 0
    changed, k = imgui.combo("Look", k, names)
    lined = game.lined
    if game.texels:
        also, lined = imgui.checkbox("Outlines", lined)
        changed = changed or also
    if changed:
        game.chose = True
        game.looks_so(sizes[k], lined)
    controls.option(game.ctl)
    cosmos_helm.options(game)
