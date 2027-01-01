"""The hub: a house to walk about in, in a headset or on a screen, with a portal in it for every world you have.

    andopy hub [FOLDER]                       # or, from a program:   from andopy_gui import hub; hub.play(folder)

A world is a program: any .py in the folder ("vrworlds" in your home, or your workspace) has a portal in the gallery,
with a picture of it as you last saw it. Walk in, and you're there; and you're back in front of it once you walk
through the portal you began beside (wayback.py: worlds that are walked about in have one), or, from anywhere, with Menu
held down and "Warp back to the hub". One that's put in the folder while you're there has its portal within a second
or two.

In the study, on the left, is a computer: sit down at it and it's Andopy, with an assistant, to write a world with. The
portal beside it goes to whatever's open there. In the dressing room, on the right, is a mirror, and in it whoever you'd
like to be: their hands are yours in the worlds, too. The doorway of mist in the hall goes to the armoury; the one
in the dressing room goes to the workshop, where things are made by hand, out of clay and cubes. Through the study is
the game room, with a TV, and through that the fun hall: nets, tubes, slides, a pit of balls and a bouncy castle.

What's in the house: house.py (its rooms), place.py (how it's drawn), worlds.py (the folder, and running a world),
desk.py and app.py (the computer, and what's on it), assistant.py, avatar.py (who's in the mirror),
armoury.py and workshop.py (what's behind the mist; bench.py has the tools), tv.py and arcade.py (the game room's TV,
and its cabinets), playhall.py (the fun hall) and fun.py (being in it).
"""
import json
import math
import os
import time

import numpy as np
from procibattle import pngio

from andopy_gui import afar, belt, carried, controls, ears, friends, gl, imgui, pieces, presence, procgen, scene, touch
from andopy_gui import vr, wayback, wrist, wristmenu
from andopy_gui.hub import arcade, armoury, avatar, desk, fun, house, meet, pane, place, playhall, shown, tv, upright, \
    workshop, worlds
from andopy_gui.homes import company
from andopy_gui.homes.shelf import FOLDER as HOMES
from andopy_gui.maker import hifi_view
from andopy_gui.maker.modes import forward, right_of

__all__ = ["Hub", "play"]

EYE, WALK, RUN = 1.65, 2.1, 4.2                          # metres; metres a second
SEAT, SAT = (house.COUCH[0], house.COUCH[1] - 0.05), 1.14                # where you sit before the TV, and your eyes
NEAR = 2.2                                               # how far off a portal wakes up
LOOK = 1.5                                               # seconds between looks at the folder
ARM = """The worlds:
    <- worlds
Your bag -> bag
Friends -> friends
The hub's menu -> menu
"""                                                      # what's on your arm (andopy_gui.wristmenu)
CARD, EDGE = (470, 640), 3                               # pixels of the panel by the mirror, and between it and the HUD
WAYS = {  # the arches that have their own place, and lead there whoever's house this is: (its arch; the example,
    # what it's called, and what that's told; its picture; its light, and its clouds'; what's said before it)
    "fun": (house.BELOW, "underhum", "The playrooms", {"ANDOPY_START": "funrooms"}, "playrooms.png",
            (0.98, 0.52, 0.80), (0.42, 0.12, 0.34), "They go on for ever, and they aren't always where you left them"),
    "pools": (house.POOLS, "underhum", "The poolrooms", {"ANDOPY_START": "poolrooms"}, "poolrooms.png",
              (0.35, 0.95, 0.92), (0.05, 0.32, 0.36), "Warm water, and nobody in it"),
    "home": (house.HOME, "your_home", "Your home", {}, "your_home.png", (1.00, 0.80, 0.45), (0.45, 0.28, 0.12),
             "A house of your own, on a street that has no end")}
PAD = {"start": ("Escape", "Menu"), "a": ("e", "Use"), "lt": ("shift_l", "Run"),
       "b": ("q", "Put away"), "rt": ("f", "Shoot")}


class Hub:
    """See the module's doc. mode: "loading", "house", "going" (into a world), "away" (in it), "back" (its headset's
    wanted again). at: feet, (x, z); yaw, pitch: which way they look."""

    def __init__(self, view, shelf=None, headset=None, land=None):
        """land: where in it one comes in, and as whom, if not in the hall as oneself (see wayback.land)."""
        self.view, self.ui, self.keys, self.pad = view, imgui.Renderer(view), controls.Controls(view), touch.layer(view)
        self.keys.lock_wanted = True
        self.stick = self.pad.stick((0.0, 0.45, 0.4, 1.0), radius=70, name="move")
        self.drag = self.pad.drag((0.4, 0.0, 1.0, 1.0), name="look")
        self.shelf = shelf or worlds.Shelf()
        afar.name = "hub"
        self.headset = headset                           # (tests: what makes them a pretend one)
        self.cam = scene.Camera(near=0.05, far=120.0, fov=72.0)
        self.cam.kind = "inside"
        self.cam.position = np.zeros(3, np.float32)
        self.at, self.yaw, self.pitch = (0.0, -1.6), 0.0, 0.0
        self.house = self.place = self._make = None
        self.mode, self.done, self.time = "loading", 0.0, 0.0
        self.picture = None                              # the file with the hub's own, once it's been taken
        self.pane = None                                 # what one that talks, or has windows, is shown on
        view.master.bind("<KeyPress>", self._key, add="+")
        self.run = self.world = self.arch = None         # the world that's being gone to, and by which way
        self.menu_open, self.running, self.report = False, True, None
        self.shut, self._looked, self._stepped, self._was = 0.0, 0.0, 0.0, None
        self._try, self._since, self.fire = 0.0, 0.0, None
        self.desk, self.seated = desk.Desk(self.shelf, self.sound), False
        self.tv, self.couch = tv.TV(self.sound), False   # the game room's, and whether you're on the couch
        self.arcade, self._was_on = arcade.Arcade(self.shelf, self.sound), None
        self.me, self.choosing, self._feet = avatar.Avatar(), False, self.at
        self.store, self.armed = armoury.Armoury(self.sound), False      # the armoury, and whether you're in it
        self.shop = workshop.Workshop(pieces.Shelf(os.path.join(self.shelf.folder, "pieces")), self.sound, self.me)
        self.crafting = False                            # whether you're in the workshop
        self.me.shelf = self.shop.shelf
        self.meet = meet.Meet(self.shelf, self.shop.shelf, self.sound, self.cam)     # friends, and their window
        self.friends = False                             # whether that's what the menu shows
        os.environ[pieces.FOLDER] = self.shop.shelf.where        # (for the worlds: what's in the bag is made of it)
        os.environ[HOMES] = os.path.join(self.shelf.folder, "homes")
        self.tools = vr.Panel(None, None, 0.52, near=True)       # what's on the workshop's tools
        self._mades = {}
        self._packed = None                              # when you came out of it with something
        carried.here = True
        self.fun = fun.Fun(self.sound)                   # the fun hall, and you in it
        self.ways, self._arts = {}, {}                   # {one of WAYS: the World behind it}, and how those look
        self._land, self._came = land, None              # (and when something let you out by one, and which)
        self.card = vr.Panel(None, None, 0.62, near=True)        # what they're chosen on, beside the mirror

    worlds = property(lambda self: self.shelf.worlds if self.meet.doors is None else self.meet.doors,
                      doc="What's behind the portals: your own, or in a friend's house theirs.")
    beyond = property(lambda self: self.armed or self.crafting, doc="Whether you're behind one of the doors of mist.")

    @property
    def stage(self):
        """The headset's, with the player in the house, or None."""
        s = vr.stage(self.view)
        return s if s is not None and s.world.want else None

    # ------------------------------------------------------------------ each frame
    def frame(self, f):
        dt = min(f.dt, 0.05)
        self.time += dt
        self.keys.pads.bind({} if self.tv.playing or self.arcade.playing else PAD)
        self.keys.lock_wanted = not self.tv.playing and not self.arcade.playing and not self.shop.working
        inside = self.mode == "house" and not self.menu_open and self.report is None and \
            not (self.seated and self.stage is None) and not self.choosing and \
            not (self.couch and self.stage is None) and not self.arcade.playing and not self.shop.working
        self.keys.update(playing=inside)
        self.stick.enabled = self.drag.enabled = inside
        self.meet.step(dt, self._here())
        getattr(self, "_" + self.mode)(f, dt)
        self.keys.end_frame()
        return self.running

    def _loading(self, f, dt):
        if self._make is None:
            self._make = self._build()
        until = time.perf_counter() + 0.03
        for self.done in self._make:
            if time.perf_counter() > until:
                break
        else:
            self._make, self.mode, self.shut = None, "house", 1.0
            if self._land is not None:
                self._landed(self._land)
                self._land = None
        scene.clear((0.03, 0.035, 0.05, 1))
        self.ui.new_frame(f)
        self._words(f, "The hub", 0.44, 1.6)
        w, h = f.width * 0.3, 8 * self.pad.scale
        x, y, dl = (f.width - w) / 2, f.height * 0.56, imgui.get_background_draw_list()
        dl.add_rect_filled((x, y), (x + w, y + h), imgui.color_u32(1, 1, 1, 0.12), h / 2)
        dl.add_rect_filled((x, y), (x + max(h, w * self.done), y + h), imgui.color_u32(1.0, 0.8, 0.5, 0.95), h / 2)
        self.ui.render()

    def _build(self):
        """The house, with a portal for each world, and room for a few more."""
        yield 0.05
        self.house = house.House(len(self.worlds) + 4)
        yield 0.4
        self.place = place.Place(self.house)
        for k in self.place.make():
            yield 0.4 + 0.4 * k
        was = self.fun.p if self.fun.on else None
        self.fun.make(self.house.fun)
        self.fun.paint()
        if was is not None:
            self.fun.enter(was, self.view)
        yield 0.75
        for _ in self.arcade.ready(self.stage):
            yield 0.8
        for w in self.worlds:                      # (one at a time: a picture takes a while)
            self.place.signs([w])
            yield 0.8
        self.place.signs(self.worlds)
        for k, (_, name, title, env, picture, *_) in WAYS.items():
            w = self.shelf.by(name, title, env)
            if w is not None:
                self.ways[k] = w
                self.place.sign_for(w)
                if k not in self._arts:
                    self._arts[k] = wayback._Art(title, os.path.join(arcade.CARDS, picture))
        yield 1.0

    # ------------------------------------------------------------------ the house
    def _house(self, f, dt):
        self._settle()
        self.shut = max(0.0, self.shut - dt * 1.6)
        if self.time - self._looked > LOOK:
            self._looked = self.time
            if self.shelf.look() or self.meet.changed:
                self.meet.changed = False
                self._changed()
                if self.mode != "house":
                    return self._loading(f, 0.0)
        if self.fire is None:
            self.fire = procgen.play("amb_fire", 0.0, loop=True, at=self.house.fire, camera=self.cam,
                                     reach=9.0) or False
        if self.meet.offer is not None and self.report is None and not self.menu_open and not self.seated:
            self._open_menu()                            # (a world that was asked for is here)
        if self.meet.enter is not None:
            door, self.meet.enter, self.menu_open = self.meet.enter, None, False
            self._to(door)
            return self._going(f, 0.0) if self.mode != "house" else None
        if self.meet.visit is not None or self.meet.homeward:
            way, self.meet.visit, self.meet.homeward = self.meet.visit, None, False
            if "home" in self.ways:
                self.go(self.ways["home"], house.HOME, way)
                return self._going(f, 0.0)
            self.meet.note("Your home's program isn't here")
        if self.keys.tap("escape") and not (self.report == "says" and self.stage is None):       # (that's its own)
            if self.menu_open and self.meet.offer is not None:
                self.meet.offer = None
            if self.seated and self.stage is None:
                if not self.ui.busy():
                    self.stand()
            elif self.choosing:
                self.choosing = False
            elif self.shop.working:
                if not self.ui.busy():
                    self._stand_back()
            elif self.tv.playing:                        # (the computer's own Escape: the controllers' is the game's)
                self.tv.stop()
            elif self.arcade.playing:
                self._step_back()
            elif self.couch and self.stage is None:
                self.rise()
            else:
                self.menu_open = not self.menu_open and self.report is None
                self._told()
        self._compute()
        self._telly(dt)
        self.arcade.step(dt, (self.at[0], self.high, self.at[1]), self.head(), self.stage, self.keys,
                         (self.gaming or self.fun.on) and not self.couch and not self.menu_open and self.report is None)
        if self._played and self.arcade.playing is None:
            self._step_back()
        if self.mode != "house":                         # (what was written is running)
            return self._going(f, 0.0)
        if self.seated and self.stage is None and self.report is None:
            scene.clear((0.05, 0.055, 0.07, 1))
            self.ui.new_frame(f)
            self.desk.app.draw((0, 0, f.width, f.height), max(15.0, min(f.height / 38, f.width / 62)), "Stand up")
            self.ui.render()
            return
        if not self.menu_open and self.report is None and not self.choosing and not self.tv.playing and \
                not self.arcade.playing:
            if not self.shop.working:
                self._walk(dt)
            if self.armed:
                self._store(dt)
            elif self.crafting:
                self._shop(dt, f)
            if self.mode != "house":
                return self._going(f, 0.0)
        self._eyes()
        self._mirror(dt)
        self._draw(f)
        self.ui.new_frame(f)
        if self.stage is not None and self.at_desk:
            self.desk.page(self.stage)
        elif self.stage is not None and self.gaming:
            self.tv.page(self.stage)
        elif self.couch and self.stage is None and not self.menu_open and self.report is None:
            em = max(15.0, f.height / 34)
            if self.tv.window((f.width - em * 23, em, em * 22, min(f.height - 2 * em, em * 24)), em, "Get up"):
                self.rise()
        if self.stage is not None and self.card in self.stage.more and \
                self.stage._strip >= CARD[0]:
            self.me.window((self.stage.size[0] + EDGE, 0, CARD[0] - EDGE, self.card.area[3]), 25.0)
        elif self.stage is not None and self.tools in self.stage.more and self.stage._strip >= CARD[0]:
            self.shop.bench.window((self.stage.size[0] + EDGE, 0, CARD[0] - EDGE, self.tools.area[3]), 24.0)
        elif self.shop.working and not self.menu_open and self.report is None:
            em = max(14.0, min(f.height / 36, f.width / 60))
            if self.shop.bench.window(self._beside(f, em), em, "Step back"):
                self._stand_back()
        elif self.choosing:
            em = max(15.0, f.height / 34)
            wide = em * 17
            if self.me.window((f.width - wide - em, em, wide, min(f.height - 2 * em, em * 26)), em, "That's me"):
                self.choosing = False
        self.friends = self.friends and self.menu_open and self.report is None
        if self.report is not None:
            self._report(f)
        elif self.meet.offer is not None:
            em = self._window(f, f"From {self.meet.host}", 34)
            self.meet.draw_offer(imgui, em)
            imgui.end()
        elif self.friends:
            if self.meet.draw(f) == "back":
                self.menu_open = self.friends = False
        elif self.menu_open:
            self._menu(f)
        elif self.mode == "house":
            self._hint(f)
            self.keys.hint(f, "Click to look about  -  Esc for the menu")
        if not self.menu_open:
            for i, (words, age) in enumerate(reversed(self.meet.notes)):
                self._words(f, words, 0.64 - 0.07 * i, 0.95, min(0.9, (6.0 - age) * 1.5))
        if self.meet.voices.mic:
            friends.microphone(self.meet.voices.talks())
        self._on_arm()
        if self.shut > 0 and self.stage is None:
            imgui.get_foreground_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             imgui.color_u32(0, 0, 0, min(1.0, self.shut)))
        self.ui.render()

    # ------------------------------------------------------------------ the mirror
    dressing = property(lambda self: self.at[0] < -house.R - 0.6 and not self.beyond,
                        doc="Whether you're in the dressing room.")

    def _mirror(self, dt):
        """Whoever's in it does what you do; and beside it is where they're chosen."""
        s, was = self.stage, self._feet
        self._feet = self.at
        if s is not None and (self.card in s.more and not self.dressing or self.tools in s.more and not self.crafting):
            s.more = []
        if self.at[0] > -3.5 or self.beyond:
            if self.crafting:                            # (clothes are cut for them, there)
                self.me._ready(dt)
            self.choosing = False
            return
        yaw, pitch, hands, head = self.yaw, self.pitch, None, self.head()
        if s is not None:
            W = np.array(s.world.origin, float)
            W[:3, 3] += (self.at[0], self.high, self.at[1])
            to = -(W[:3, :3] @ s.head.R)[:, 2]
            yaw, pitch = math.degrees(math.atan2(to[0], to[2])), math.degrees(math.asin(max(-1.0, min(1.0, to[1]))))
            hands = []
            for h in s.hands:
                m = np.eye(4)
                m[:3, :3], m[:3, 3] = h.aim.R, h.grip.p
                hands.append((W @ m @ presence.FLIP, {"hold": "fist"}.get(h.shape, h.shape)) if h.here else None)
            if self.dressing:
                p = (house.GLASS + 0.62, 1.42, -house.MIRROR[0] / 2 - 0.22)
                tall = min(CARD[1], s.size[1])
                self.card.area = s.size[0] + EDGE, 0, s.size[0] + CARD[0], tall
                self.card.at = np.linalg.inv(W) @ vr.place(p, 42.0)
                s.strip, s.more = CARD[0], [self.card]
        going = math.dist(was, self.at) / max(dt, 1e-3)
        self.me.step(dt, self.at, head, yaw, pitch, going, hands, EYE)
        if self.me.fresh:
            self.me.fresh = False
            if s is not None:
                s.dress()

    # ------------------------------------------------------------------ the computer
    at_desk = property(lambda self: self.at[0] > house.STUDY[0] + 0.4 and self.at[1] > -house.STUDY[2] and
                       not self.beyond,
                       doc="Whether you're in the study.")
    high = property(lambda self: float(self.shop.eye[1]) if self.shop.working else
                    self._sat if self.seated or self.couch or self._played else EYE + (
                        self.fun.p[1] - self.fun.duck if self.fun.on else 0.0),
                    doc="How high your eyes are.")

    def sit(self):
        """Down at the computer."""
        self.at, self.yaw, self.pitch, self._was = desk.SEAT, 90.0, -8.0, None
        self.seated, self.shut, self._sat = True, 0.6, desk.SAT
        self.keys.unlock()

    _sat = desk.SAT

    def _settle(self):
        """In a headset, just sat down: it's their head that's at the desk, wherever in their own room they are."""
        s = self.stage
        if (self.seated or self.couch) and self.shut > 0 and s is not None and s.world.on:
            p, seat = s.world.origin[:3, :3] @ s.head.p, SEAT if self.couch else desk.SEAT
            self.at = seat[0] - float(p[0]), seat[1] - float(p[2])
            self._sat = (SAT if self.couch else desk.SAT) - max(-0.6, min(0.6, float(p[1])))

    def stand(self):
        self.desk.app.save()
        self.seated, self.at, self._was, self.shut = False, (desk.SEAT[0] - 0.35, 0.0), None, 0.6

    # ------------------------------------------------------------------ the game room
    gaming = property(lambda self: house.GAME[0] < self.at[0] < house.GAME[1] + 0.4 and
                      self.at[1] < house.GAME[2] and not self.beyond,
                      doc="Whether you're in the game room.")

    def lounge(self):
        """Down on the couch, before the TV."""
        self.at, self.yaw, self.pitch, self._was = SEAT, 180.0, 4.0, None
        self.couch, self.shut, self._sat = True, 0.6, SAT
        self.keys.unlock()

    def rise(self):
        self.tv.stop()
        self.couch, self.at, self._was, self.shut = False, (SEAT[0] + 1.40, SEAT[1]), None, 0.6

    _played = False                                      # whether you're bent over a cabinet, on a screen

    def _step_up(self, c):
        """To a cabinet, to play it with the controllers or the keys. On a screen, that's what you look at then."""
        self.arcade.play(c)
        if self.stage is None:
            m = c.at @ upright.SCREEN
            n = m[:3, 2]
            p = m[:3, 3] + n * 0.50 - m[:3, 1] * 0.03
            self.at, self._sat, self._was, self.shut = (float(p[0]), float(p[2])), float(p[1]), None, 0.5
            self.yaw, self.pitch = math.degrees(math.atan2(-n[0], -n[2])), math.degrees(math.asin(-n[1]))
            self._played = c
            self.keys.unlock()

    def _step_back(self):
        self.arcade.stop()
        if self._played:
            p = self._played.at @ (0.0, 0.0, 0.95, 1.0)
            self.at, self.pitch, self._was, self.shut, self._played = (float(p[0]), float(p[2])), -6.0, None, 0.5, False

    def _telly(self, dt):
        """What's on the TV, and who has the controllers."""
        s, here = self.stage, self.gaming and not self.menu_open and self.report is None
        self._films()
        self.tv.step(dt, (self.at[0], self.high, self.at[1]), s, self.keys.pads.state, here)
        p, c, r = self.place.lamps[self.house.lit]
        self.place.lamps[self.house.lit] = p, self.tv.light * 5.0, r

    def _films(self):
        """What friends show on the TV and the big screen, and what of yours they see."""
        m, T = self.meet, self.tv
        T.friends = m.on and m.room.hosting
        shares = T.shown if T.shared and T.friends else None
        if shares is not self._shares:
            self._shares = shares
            m.share(shares)
        for name, to, at in (("tv", T, tv.AT), ("hall", self.fun, None)):
            film = m.film(name)
            if film is not to.film:
                to.film = film
                if name == "tv" and film is not None:
                    T.open = False
            if film is not None and film.speaker is None:
                a = procgen.audio()
                if a is not None:
                    at = at or tuple(float(v) for v in self.fun.hall.screen[:3, 3])
                    film.speaker = a.Stream(shown.RATE, 1, 0.8, volume=0.9)
                    ears.follow(film.speaker.voice, ears.Place(at, self.cam, 26.0 if name == "tv" else 45.0))

    _shares = None                                       # the window on your TV that your friends see

    def _compute(self):
        """What's done at the computer, and what it asks for."""
        app, s = self.desk.app, self.stage
        if s is not None:
            if self.at_desk and not self.menu_open and self.report is None:
                s.board.rest()
                self.desk.hands(s, (self.at[0], self.high, self.at[1]), self.ui)
            else:
                self.desk.leave(s, self.ui.io)
        here = next((w for w in self.shelf.worlds if w.path == app.path), None)
        if here is not self.place.here:
            self.place.here = here
            if here is not None:
                self.place.sign_for(here)
        wants, app.wants = app.wants, None
        if wants == "leave":
            self.stand()
        elif wants is not None and here is not None:
            self.go(here, self.house.here)

    def _changed(self):
        """The folder has: so have the portals. More than there are arches for is another house."""
        if len(self.worlds) > len(self.house.arches):
            self.mode = "loading"
        else:
            was = [w.name for w in self.place.worlds]
            self.place.signs(self.worlds)
            if was != [w.name for w in self.worlds]:     # (not for a friend's picture that's come)
                self.sound("discovery", 0.35)

    def _walk(self, dt):
        k, s = self.keys, self.pad.scale
        dx, dy = k.look(self.drag)
        self.yaw -= dx / s * 0.3
        self.pitch = max(-80.0, min(80.0, self.pitch - dy / s * 0.3))
        mx, my = self.stick.value
        typing = self.ui.io.want_text_input                      # (at the computer, on a keyboard you can't see)
        if not typing:
            mx, my = mx + k.axis(("a", "left"), ("d", "right")), my + k.axis(("w", "up"), ("s", "down"))
        if self.seated or self.couch:
            if math.hypot(mx, my) > 0.6:
                self.rise() if self.couch else self.stand()
            return
        if not typing and self._by_couch() and k.tap("e"):
            return self.lounge()
        if not typing and not self.beyond and self.desk.near(self.at) and k.tap("e"):
            return self.sit()
        if not typing and self.dressing and self.stage is None and k.tap("e"):
            self.choosing = True
            self.keys.unlock()
        if not typing and self.crafting and self.stage is None and k.tap("e"):
            if self.shop.by_bench(self.at):
                self.shop.sit(self.at)
                return self.keys.unlock()
            if self.shop.sight:
                self.shop.bench.open(self.shop.sight)
        if not typing and not self.beyond and self.arcade.near is not None and k.tap("e"):
            return self._step_up(self.arcade.near)
        go = (forward(self.yaw) * -my + right_of(self.yaw) * mx) / max(1.0, math.hypot(mx, my))
        go = go * (RUN if k.down("shift_l", "shift") else WALK)
        if not self.beyond and playhall.Hall.through(*self.at):
            return self._play(dt, go, not typing)
        go = go * dt
        was, self.at = self.at, (self.store if self.armed else self.shop if self.crafting else self.house).walk(
            self.at, (float(go[0]), float(go[2])))
        self._stepped += math.dist(was, self.at)
        if self._stepped > 0.75:
            self._stepped = 0.0
            self.sound("footstep_stone" if self.beyond else "footstep_wood", 0.16)
        self._through()

    def _play(self, dt, go, keys):
        """In the fun hall. A jumps there, and held down it bounces higher."""
        it, k = self.fun, self.keys
        if not it.on:
            near = math.dist(self.at, (it.p[0], it.p[2])) < 0.5          # (back from a world, say: where you were)
            it.enter(it.p if near else (self.at[0], 0.0, self.at[1]), self.view)
        jump, hold = keys and (k.tap("space") or k.tap("e")), keys and k.down("space", "e")
        look = None
        if self.stage is not None and self.stage.world.on:
            look = self.head(), -(self.stage.world.origin[:3, :3] @ self.stage.head.R)[:, 2]
        elif it.on:
            look = it.p + (0.0, fun.TALL - it.duck, 0.0), forward(self.yaw, self.pitch)
        p = it.step(dt, forward(self.yaw), go, jump, hold, look)
        self.at, self._was = (float(p[0]), float(p[2])), None
        for k in ("fun", "pools"):
            if k in self.ways and self._up_to(WAYS[k][0], self.head()) and abs(p[1] - WAYS[k][0].at[1]) < 0.5:
                return self.go(self.ways[k], WAYS[k][0])
        if not playhall.Hall.through(*self.at):
            it.leave()

    def _by_couch(self):
        return self.gaming and not self.couch and math.dist(self.at, house.COUCH) < 1.7

    def head(self):
        """Where the head is in the house, (x, y, z): the player walks about in their own room, too."""
        p = np.array((self.at[0], self.high, self.at[1]))
        s = self.stage
        if s is not None and s.world.on:
            p = p + (s.world.origin @ np.append(s.head.p, 1.0))[:3]
        return p

    def _here(self):
        """Where you are, for friends in the hub (meet.py)."""
        if not self.meet.on:
            return None
        if self.mode in ("going", "away", "back"):
            return meet.here(self._off, (0, 0, 0), (0, EYE, 0))
        floor = self.fun.p[1] if self.fun.on else 0.0
        at, s, W = (self.at[0], floor, self.at[1]), self.stage, None
        if s is not None and s.world.on:
            W = np.array(s.world.origin, float)
            W[:3, 3] += (self.at[0], self.high, self.at[1])
        return meet.here(self._room, at, self.head(), s if W is not None else None, W, self.yaw, self.pitch,
                         self.seated or self.couch)

    _room = property(lambda self: "armoury" if self.armed else "workshop" if self.crafting else "hall",
                     doc="Which place you're in, for friends.")

    def _tags(self, glow, back):
        self.meet.tags(self._room, glow, back, (self.at[0], self.high, self.at[1]))

    def _through(self):
        """Whether that step was through a portal."""
        p = self.head()
        was, self._was = self._was, (float(p[0]), float(p[2]))
        if was is None or math.dist(was, self._was) > 1.0:
            return
        if self.armed:
            return self._out() if self._crossed(armoury.DOOR, was, p) else None
        if self.crafting:
            return self._home() if self._crossed(workshop.DOOR, was, p) else None
        if self._crossed(self.house.mist, was, p):
            return self._in()
        if self._crossed(self.house.shop, was, p):
            return self._craft()
        ways = [(a, self.worlds[a.n]) for a in self.house.arches[:len(self.worlds)]]
        if self.place.here is not None:
            ways.append((self.house.here, self.place.here))
        if "home" in self.ways:
            ways.append((house.HOME, self.ways["home"]))
        for arch, world in ways:
            if self._crossed(arch, was, p):
                return self.go(world, arch)

    def _crossed(self, arch, was, p):
        return arch.through(was, self._was) or self._up_to(arch, p)

    @staticmethod
    def _up_to(arch, p):
        """Whether they're in its very opening (there's a wall behind it)."""
        front = np.linalg.inv(arch.matrix) @ (*p, 1.0)
        return abs(front[0]) < 0.6 and 0.0 < front[2] < 0.42

    # ------------------------------------------------------------------ the armoury
    def _in(self):
        """Through the mist: the way you look stays as it is."""
        self.armed, self.at, self._was, self.shut = True, (0.0, 3.0), None, 0.8
        bag = carried.bag()
        mine = [q for q in bag.weapons if q["look"]["maker"] == "hub"]
        out = next((i for i, q in enumerate(mine) if q is bag.out), None) if self.stage is None else None
        self.store.enter([(q["look"]["kind"], q["look"]["style"]) for q in mine], out)
        if self.fire:
            self.fire.volume = 0.0

    def _out(self):
        self.armed, self.at, self._was, self.shut = False, (0.0, -house.R + 1.3), None, 0.8
        self._pack()
        self.store.leave()
        self.sound("warp_in", 0.2)

    # ------------------------------------------------------------------ the workshop
    def _craft(self):
        """Through the other mist."""
        self.crafting, self.at, self.yaw, self._was, self.shut = True, (0.0, 3.0), self.yaw + 180.0, None, 0.8
        self.shop.enter()
        if self.fire:
            self.fire.volume = 0.0

    def _home(self):
        m = self.house.shop.matrix
        p = m[:3, 3] + m[:3, 2] * 1.3
        self.shop.leave()
        self.crafting, self.at, self._was, self.shut = False, (float(p[0]), float(p[2])), None, 0.8
        self.yaw += 180.0                                # (the two doors face opposite ways: whoever goes on, goes on)
        self.sound("warp_in", 0.2)

    def _shop(self, dt, f):
        s, it = self.stage, self.shop
        if s is not None:
            it.working = False
            W = np.array(s.world.origin, float)
            W[:3, 3] += (self.at[0], self.high, self.at[1])
            it.step(dt, W, s.hands)
            tall = min(CARD[1], s.size[1])
            self.tools.area = s.size[0] + EDGE, 0, s.size[0] + CARD[0], tall
            head = self.head()
            a = math.atan2(head[0], head[2]) if math.hypot(head[0], head[2]) > 0.2 else self._stood
            a = self._stood = a if abs((a - self._stood + math.pi) % (2 * math.pi) - math.pi) > 0.6 else self._stood
            p = np.array((math.sin(a - 0.95), 0.0, math.cos(a - 0.95))) * 0.62       # on the left, from where you stand
            self.tools.at = np.linalg.inv(W) @ vr.place((p[0], 1.22, p[2]), math.degrees(a) + 22.0)
            s.strip, s.more = CARD[0], [self.tools]
            by = [it.at_stand((W @ (*h.grip.p, 1.0))[:3]) for h in s.hands if h.here]
            it.sight = next((n for n in by if n), None)
            return
        if not it.working:
            eye, to = np.array((self.at[0], self.high, self.at[1])), forward(self.yaw, self.pitch)
            rows = [(p + (0, workshop.HIGH, 0) - eye, n) for p, n in zip(it._stands(), it.kept())]
            rows = [(q @ to / np.linalg.norm(q), n) for q, n in rows if np.linalg.norm(q) < 2.8]
            it.sight = max(rows)[1] if rows and max(rows)[0] > 0.95 else None
            return
        x0 = self._beside(f, max(14.0, min(f.height / 36, f.width / 60)))[0]

        def ray(x, y):
            t = math.tan(math.radians(self.cam.fov) / 2)
            u, v = (2 * x / f.width - 1) * t * f.width / f.height, (1 - 2 * y / f.height) * t
            z = np.asarray(forward(self.yaw, self.pitch), float)
            right = np.cross(z, (0.0, 1.0, 0.0))
            right /= np.linalg.norm(right)
            way = z + right * u + np.cross(right, z) * v
            return it.eye, way / np.linalg.norm(way)
        it.look(dt, self.keys, ray, self.keys.pointer[0] < x0 and not self.ui.busy())
        e, to = it.eye, it.over - it.eye
        self.at, self._was = (float(e[0]), float(e[2])), None
        self.yaw = math.degrees(math.atan2(to[0], to[2]))
        self.pitch = math.degrees(math.asin(max(-1.0, min(1.0, to[1] / np.linalg.norm(to)))))

    _stood = 0.0                                         # (round the bench: where the tools' panel is for)

    def _stand_back(self):
        """From the bench, on a screen."""
        a = math.radians(self.shop.turn)
        self.shop.working = False
        self.shop.bench.let_go()
        self.shop.bench.save()
        self.at, self.pitch, self._was = (1.3 * math.sin(a), 1.3 * math.cos(a)), -12.0, None

    @staticmethod
    def _beside(f, em):
        """Where the tools' window is on a screen: (left, top, wide, high)."""
        wide = min(em * 22, f.width * 0.45)
        return f.width - wide - em * 0.6, em * 0.6, wide, min(f.height - 1.2 * em, em * 40)

    def _on_arm(self):
        """What's on your arm: the time, your tickets, and the way to any world."""
        w = wrist.of(self.view)
        if w.menu is None:
            w.menu = wristmenu.Menu(ARM, {"bag": self._open_bag, "menu": self._open_menu,
                                             "friends": self._open_friends}, None, {
                "worlds": lambda: [(x.title, lambda x=x: self._to(x)) for x in self.worlds]}, title="The hub")
        if self.mode != "house" or self.menu_open or self.report is not None or self.seated or self.couch or \
                self.gaming or self.crafting:
            w.toggle(False)
            return
        near = self._nearest()[0]
        to = [self.worlds[near.n].title] if near in self.house.arches[:len(self.worlds)] else []
        w.show((), [time.strftime("%H:%M"), f"{self.fun.games.purse.tickets} tickets"] + to)

    def _open_bag(self):
        wrist.of(self.view).toggle(False)
        carried.showing = True

    def _open_menu(self):
        wrist.of(self.view).toggle(False)
        self.menu_open = True

    def _open_friends(self):
        self._open_menu()
        self.friends = True

    def _to(self, world):
        wrist.of(self.view).toggle(False)
        k = self.worlds.index(world) if world in self.worlds else len(self.house.arches)
        self.go(world, self.house.arches[k] if k < len(self.house.arches) else None)

    def _pack(self):
        """What's in your hands and holsters goes with you, into every world: all full, as this is where that's done."""
        bag, (some, out) = carried.bag(), self.store.carried()
        mine = [carried.weapon(*q) for q in some]
        bag.things = [q for q in bag.things if q["kind"] != "weapon" or q["look"]["maker"] != "hub"] + mine
        for q in bag.weapons:
            q["shots"] = q["full"]
        bag.out = mine[out] if out is not None else bag.out if any(q is bag.out for q in bag.things) else None
        bag.keep()
        self._packed = self.time if mine else None

    def _holsters(self):
        """With a headset: where they are, in the house's axes or the armoury's: {name: a 4x4 matrix}."""
        b = belt.of(self.view)
        if b is None:
            return {}
        b.lend()                                         # (its waist follows you: what's in it is our own affair)
        W = np.array(self.stage.world.origin, float)
        W[:3, 3] += (self.at[0], self.high, self.at[1])
        return {p: W @ b.place(p) @ belt.MODEL @ belt.LIES.get(p, np.eye(4)) for p in (*carried.SMALL, "pouch_4")}

    def _worn(self):
        """What you have on you, for Place.draw's more: not in the fun hall, where it's nobody's business."""
        if self.stage is None or self.fun.on or self.mode != "house":
            return []
        rows, places = [], self._holsters()
        for q in carried.bag().weapons:
            if q["look"]["maker"] == "craft":
                thing = self._made(q["look"]["name"])
                at = next((p for p in (carried.LONG if carried.is_long(q) else carried.SMALL) if p in places), None)
                if at is not None and thing is not None:
                    rows.append((thing, places.pop(at)))
                continue
            if q["look"]["maker"] != "hub":
                continue
            kind, style = q["look"]["kind"], q["look"]["style"]
            at = next((p for p in armoury.HOLSTERS[kind] if p in places), None)
            if at is not None:
                rows.append((self.store.thing(kind, style), places.pop(at)))
        return rows

    def _made(self, name):
        """The Thing of a piece that you have on you."""
        if name not in self._mades:
            a = pieces.model(name)
            self._mades[name] = hifi_view.Thing(a) if a is not None and len(a["idx"]) else None
        return self._mades[name]

    def _store(self, dt):
        s, k = self.stage, self.keys
        self.store.places = self._holsters()
        if s is None and k.tap("r"):
            self.store.swap()
        if s is not None:
            W = np.array(s.world.origin, float)
            W[:3, 3] += (self.at[0], self.high, self.at[1])
            return self.store.step(dt, W, s.hands)
        self.store.look(dt, (self.at[0], self.high, self.at[1]), forward(self.yaw, self.pitch), k.tap(1, "f"),
                        k.down(1, "f"), k.tap("e"), k.tap("q"))

    def _eyes(self):
        self.cam.target = forward(self.yaw, self.pitch).astype(np.float32)
        self.cam.at, self.cam.tall = (self.at[0], self.high, self.at[1]), EYE
        self.cam.sits, self.cam.sunk = bool(self.seated or self.couch), self.fun.duck if self.fun.on else 0.0
        if self.fire and not self.beyond:
            self.fire.volume = 0.5

    def _nearest(self):
        """(the arch that's nearest and in front of you, how near: 0 to 1), or (None, 0)."""
        p, best = self.head(), (None, 0.0)
        for arch in (armoury.DOOR,) if self.armed else (workshop.DOOR,) if self.crafting else (
                *self.house.arches, self.house.here, self.house.shop, house.HOME):
            q = np.linalg.inv(arch.matrix) @ (*p, 1.0)
            d = math.hypot(q[0], q[2])
            if q[2] > -0.1 and d < NEAR and 1.0 - d / NEAR > best[1]:
                best = arch, 1.0 - d / NEAR
        return best

    def _draw(self, f):
        arch, near = self._nearest()
        eye = (self.at[0], self.high, self.at[1])
        some = self.meet.rows(self._room)
        if self.armed or self.crafting:
            return (self.store if self.armed else self.shop).draw(
                self.place, self.cam, f, eye, self.time, near, 1.0 - min(1.0, self.shut), some, self._tags)
        if self.fun.on:
            rooms = ("fun", "games") if self.at[0] < playhall.WEST + 3.0 else ("fun", )
        else:
            rooms = [r for r in self.house.parts if r != "fun" or self._fun_seen()]
        worn, busy = self._worn(), self.at[0] > 3.0
        fun = self.fun.rows() if busy and self._fun_seen() else []
        self.place.draw(self.cam, f, eye, self.time, rooms=rooms, near={} if arch is None else {arch.n: near},
                        mirror=self.me.rows() if self.at[0] < -3.5 else None, beat=1.0 - min(1.0, self.shut),
                        more=(self.desk.rows() + self.arcade.rows() + fun if busy else []) + worn + some,
                        glows=self._glows if busy else self._quiet)

    def _own_ways(self, glow, back):
        """The arches that have a place of their own."""
        for k, art in self._arts.items():
            arch, *_, colour, tint, _ = WAYS[k]
            if k not in self.ways or self.fun.on != (k != "home"):
                continue
            m = back @ arch.matrix
            eye = (np.linalg.inv(np.asarray(glow.view, float) @ m) @ (0, 0, 0, 1))[:3]
            if 0.0 < eye[2] < 26.0:
                d = math.dist(self.head(), arch.at + (0, EYE, 0))
                art.draw(glow.view, glow.proj, m, eye, max(0.0, 1.0 - d / NEAR), 0.55 * (1.0 - min(1.0, self.shut)),
                         self.time, colour=colour, tint=tint)

    def _quiet(self, glow, back):
        """What shines, with none of the rooms in sight that have more of it."""
        self._own_ways(glow, back)
        self._tags(glow, back)

    def _glows(self, glow, back):
        self.desk.glows(glow, back)
        self.tv.glows(glow, back)
        self.arcade.glows(glow, back)
        self._own_ways(glow, back)
        if self._fun_seen():
            self.fun.glows(glow, back, (self.at[0], self.high, self.at[1]), self.place.lamps,
                           1.0 - min(1.0, self.shut))
        self._tags(glow, back)

    def _fun_seen(self):
        """Whether anything of the fun hall can be: there, or through its door."""
        p = self.head()
        return self.fun.on or house.to_the_fun_hall(p[0], p[2])

    # ------------------------------------------------------------------ into a world, and back
    def go(self, world, arch=None, visit=None):
        """Off to a world, through an arch if that's how. visit: the way to a friend's home (meet.Meet.visit)."""
        if isinstance(world, meet.Door):
            if world.mine is None:                       # (nothing of theirs is run before you've said yes to it)
                return self.meet.ask(world)
            world = world.mine
            self.place.sign_for(world)
        self.world, self.arch, self._was_on = world, arch, self.tv.shown
        self.tv.off()
        self._step_back()
        self.arcade.off()
        self.desk.app.save()
        self.menu_open, self.mode, self._since = False, "going", self.time
        if self.armed:                                   # (from the menu)
            self._out()
        if self.crafting:
            self._home()
        self.sound("warp_in", 0.5)
        if self.fire:
            self.fire.volume = 0.0
        home = world is self.ways.get("home")
        self._off = f"at {visit['name']}'s home" if visit else "at home" if home else f"in {world.title}"
        self.run = worlds.Run(world, vr.stage(self.view) is not None, {
            wayback.PICTURE: self._own_picture(), **({company.VISIT: json.dumps(visit)} if visit else {})},
                              page=True, friends=self.meet.on)
        self.meet.gone(world, self.run.folder, home)
        self.pane = pane.Pane(self.run) if self.run.term is not None else None

    def _own_picture(self):
        """What a world's portal back here (andopy_gui.wayback) shows: the gallery, from the hall."""
        if self.picture is None:
            self.picture = os.path.join(self.shelf.folder, worlds.PICTURES, "the hub.png")
            t, was = scene.RenderTarget(640, 400), scene.through
            cam = scene.Camera((0, 0, 0), (0.0, -0.10, 1.0), fov=62.0, near=0.05, far=120.0)
            scene.through = None                         # (it's for no headset's eyes)
            try:
                with t:
                    self.place.draw(cam, t, (0.0, EYE, house.R - 0.5), self.time)
                pngio.write_png(self.picture, np.ascontiguousarray(t.read_pixels()[..., :3]))
            except OSError:                              # (nowhere to put it: clouds will do)
                pass
            finally:
                scene.through = was
                t.delete()
        return self.picture

    def _going(self, f, dt):
        """It's loading: there's its portal, and the stars."""
        run, took = self.run, self.time - self._since
        if self.keys.tap("escape"):
            return self._arrive()
        if self.pane is not None:
            self.pane.step()
            if took > 1.0:                               # it's shown on a page, in the house
                self.report, self.mode = "says", "house"
                return
        elif run.over:                                   # (it went wrong)
            return self._arrive()
        self.cam.target = forward(self.yaw).astype(np.float32)
        s = min(1.0, took / 1.2)
        self.place.between(self.cam, f, self.world, self.time, self.yaw, 3.4 - 0.8 * s, 0.3 + 0.7 * s)
        self.ui.new_frame(f)
        self._words(f, f"To {self.world.title}" + "." * (1 + int(took * 2) % 3), 0.80, 1.2)
        said = run.said.strip().split("\n")[-1][:90] if took > 1.0 else ""
        if said:
            self._words(f, said, 0.88, 0.85, 0.6)
        self.ui.render()
        if self.pane is not None:
            pass
        elif run.vr and run.ready and took > 1.2:
            vr.stop(self.view)                           # the headset's its own from here
            run.go()
            self._hide()
        elif not run.vr and took > 1.6:
            self._hide()

    def _hide(self):
        self.mode = "away"
        self.keys.unlock()
        if not self.run.vr and hasattr(self.view.master, "iconify"):
            self.view.master.iconify()

    def _away(self, f, dt):
        """The player's in the world: there's nothing for the hub to do but wait."""
        scene.clear((0.02, 0.02, 0.03, 1))
        self.ui.new_frame(f)
        self._words(f, f"You're in {self.world.title}", 0.46, 1.2)
        self._words(f, "The hub's here again when it's over", 0.56, 0.9, 0.6)
        self.ui.render()
        time.sleep(0.05)
        if self.run.over:
            self.mode, self._try = "back", 0.0
            if not self.run.vr and hasattr(self.view.master, "deiconify"):
                self.view.master.deiconify()

    def _back(self, f, dt):
        """The headset again: at once, or as soon as it can be had."""
        if self.run.vr and vr.stage(self.view) is None:
            if self.time >= self._try:
                self._try = self.time + 2.0
                vr.start(self.view, None if self.headset is None else self.headset())
            if vr.stage(self.view) is None:
                scene.clear((0.02, 0.02, 0.03, 1))
                self.ui.new_frame(f)
                self._words(f, "Waiting for the headset", 0.46, 1.2)
                self._words(f, vr.why or "", 0.56, 0.85, 0.6)
                self._words(f, "Esc: go on without it", 0.64, 0.9, 0.8)
                self.ui.render()
                if not self.keys.tap("escape"):
                    return
        self._arrive()

    def _arrive(self):
        """In the house again, before the portal that was gone into."""
        self.meet.home()
        run, self.run = self.run, None
        if self.pane is not None:
            self.pane.close()
            self.pane = None
        run.stop()
        self.report = (self.world, run.error or run.said) if run.error or not self.world.draws and run.said else None
        app = self.desk.app
        if self.world.path == app.path:                  # (what's open on the computer: it says there how that went)
            app.told(run.error or run.said, bool(run.error))
        land = run.landed
        run.close()
        carried.bag().read()                             # (it's been in there with you)
        if land is not None:
            self._landed(land)
        elif self.seated:
            self.report = None
        elif self.arch is not None:
            n = self.arch.matrix[:3, 2]
            p = self.arch.matrix[:3, 3] + n * 1.3
            self.at, self.yaw = (float(p[0]), float(p[2])), math.degrees(math.atan2(n[0], n[2]))
            if self.arch in (house.BELOW, house.POOLS):
                self.fun.enter((self.at[0], self.arch.at[1], self.at[1]), self.view)
        self.pitch, self._was, self.shut, self.mode = 0.0, None, 1.0, "house"
        self.place.look_at(self.world)
        if self._was_on is not None:                     # (the TV's as it was)
            self.tv.show(self._was_on)
            self.tv.open, self._was_on = False, None

    # ------------------------------------------------------------------ words, and windows
    def _landed(self, land):
        """Out of a world by another way than the one in (wayback.land): before one of WAYS."""
        if isinstance(land.get("who"), dict):
            self.me.become(land["who"])
        k = land.get("where")
        if k not in WAYS:
            return
        self.seated = self.couch = self.choosing = self._played = False
        self.report = None
        m = WAYS[k][0].matrix
        p, n = m[:3, 3] + m[:3, 2] * 1.3, m[:3, 2]
        self.at, self.yaw = (float(p[0]), float(p[2])), math.degrees(math.atan2(n[0], n[2]))
        if k != "home":
            self.fun.enter((self.at[0], float(m[1, 3]), self.at[1]), self.view)
        self._came = self.time, k, land.get("by")

    def _words(self, f, text, y, size=1.0, alpha=0.95, wide=None):
        """A line in the middle, y of the way down; wide: of the left part that's so wide."""
        if not text:
            return
        size *= 1.3 if vr.stage(self.view) is not None else 1.0
        font, px = imgui.get_font(), imgui.get_font_size() * size
        w = imgui.calc_text_size(text)[0] * size
        wide = wide or f.width
        k = min(1.0, wide * 0.94 / max(1.0, w))
        dl, x, y = imgui.get_background_draw_list(), (wide - w * k) / 2, f.height * y
        p = 7 * self.pad.scale
        if self.mode == "house":
            dl.add_rect_filled((x - p * 1.6, y - p * 0.7), (x + w * k + p * 1.6, y + px * k + p * 0.7),
                               imgui.color_u32(0.02, 0.02, 0.04, 0.55), p)
        dl.add_text_font_ptr(font, px * k, (x, y), imgui.color_u32(1.0, 0.95, 0.86, alpha), text)

    def _hint(self, f):
        """What's behind the portal you're before."""
        arch, near = self._nearest()
        if self.armed:
            return self._try_out(f, near)
        if self.crafting:
            return self._make_hint(f, near)
        if self.desk.near(self.at) and not self.seated:
            pad = self.stage is not None or self.keys.pads.active
            return self._words(f, f"{'A' if pad else 'E'}: sit down at the computer", 0.90, 1.0)
        said = self.arcade.words(self.stage is not None, self.keys.pads.active) if self.gaming or self.fun.on else None
        if said:
            return self._words(f, said, 0.94 if self.arcade.playing else 0.90, 1.0)
        if self.fun.on:
            if self._came is not None and self.time - self._came[0] < 9.0:
                self._words(f, "The arch lets you out in the fun hall" if self._came[2] == "arch" else
                            "The slide lets you out in the fun hall", 0.72, 1.25)
                if self.me.myself:
                    self._words(f, "You're still who you were in there. The mirror knows who you are", 0.80, 0.9, 0.8)
                return
            for k in ("fun", "pools"):
                arch = WAYS[k][0]
                if k in self.ways and math.dist(self.fun.p, arch.at) < 1.9:
                    self._words(f, WAYS[k][2], 0.72, 1.25)
                    return self._words(f, WAYS[k][-1], 0.80, 0.9, 0.8)
            return self._fun_hint(f)
        if self._by_couch():
            pad = self.stage is not None or self.keys.pads.active
            return self._words(f, f"{'A' if pad else 'E'}: sit down before the TV", 0.90, 1.0)
        if self.dressing and self.stage is None and not self.choosing:
            return self._words(f, f"{'A' if self.keys.pads.active else 'E'}: choose who you are", 0.90, 1.0)
        if arch is None or near < 0.12 or self.seated:
            if self._packed is not None and self.time - self._packed < 8.0:
                self._words(f, "What you're carrying goes through the portals with you", 0.72, 1.1)
                where = "Your bag's in the menu" if self.stage is not None else "F2: your bag"
                self._words(f, "Only the armoury fills it again.  " + where, 0.80, 0.9, 0.8)
            return
        if arch is self.house.shop:
            self._words(f, "The workshop", 0.72, 1.25)
            return self._words(f, "Make things by hand, of clay and cubes: they go with you", 0.80, 0.9, 0.8)
        if arch is house.HOME:
            self._words(f, WAYS["home"][2], 0.72, 1.25)
            return self._words(f, WAYS["home"][-1], 0.80, 0.9, 0.8)
        w = self.place.here if arch.n == -2 else self.worlds[arch.n] if arch.n < len(self.worlds) else None
        if w is not None:
            self._words(f, w.title, 0.72, 1.25)
            self._words(f, w.about, 0.80, 0.9, 0.8)
        else:
            self._words(f, "Nothing's behind this one yet", 0.72, 1.0)
            self._words(f, "A .py in the vrworlds folder is a portal", 0.79, 0.9, 0.8)

    def _fun_hint(self, f):
        """What there's to be done in the fun hall, the first while."""
        it, pad = self.fun, self.stage is not None or self.keys.pads.active
        said = it.games.words(pad, self.stage is not None)
        if said is not None:
            n = it.games.purse.tickets
            self._words(f, said, 0.86, 0.9, 0.9)
            return self._words(f, f"{n:,} TICKET{'S' if n != 1 else ''}", 0.93, 0.8, 0.7)
        if it.time > 40.0:
            return
        said = f"Hold {'A' if pad else 'Space'} to bounce higher" if it.bouncing else \
            "Grip a ball, and throw it" if it.wading and self.stage is not None else \
            "Grip a net, a rung or an edge to climb" if self.stage is not None else \
            f"{'A' if pad else 'Space'}: jump.  Walk at a ladder to climb it"
        self._words(f, said, 0.93, 0.85, 0.7)

    def _try_out(self, f, near):
        """In the armoury: what's to be done there."""
        said, pad = self.store.words(), self.keys.pads.active
        if said is not None:
            self._words(f, said[0], 0.72, 1.2)
            take = "" if self.stage is not None else f"{'A' if pad else 'E'}: take it"
            self._words(f, said[1] or take, 0.80, 0.9, 0.8)
        elif near > 0.35 and self.cam.target[2] > 0.3:
            self._words(f, "Back to the hub", 0.72, 1.2)
        elif self.stage is not None and self.store.time - self.store.since < 9.0:
            self._words(f, "Grip to take one, trigger to shoot. Let go at your hip or over a shoulder to keep it", 0.80,
                        0.9, 0.8)
        elif self.stage is None and self.store.held(1) is not None:
            self._words(f, f"{'RT' if pad else 'Click'}: use it   {'B' if pad else 'Q'}: let go of it"
                        + ("" if pad else "   R: the next you have"), 0.93, 0.85, 0.7)
        if self.stage is None and not self.menu_open:
            x, y, dl = f.width / 2, f.height / 2, imgui.get_background_draw_list()
            dl.add_circle_filled((x, y), 2.5 * self.pad.scale, imgui.color_u32(1, 1, 1, 0.8))

    def _make_hint(self, f, near):
        it, pad = self.shop, self.keys.pads.active
        if it.working:
            return self._words(f, "Left button: the tool.  Right: round it.  Wheel: nearer.  Shift + wheel: its size",
                               0.95, 0.75, 0.6, self._beside(f, max(14.0, min(f.height / 36, f.width / 60)))[0])
        if near > 0.35 and (self.cam.target[2] > 0.3 or self.stage is not None) and it.bench.tip is None:
            return self._words(f, "Back to the dressing room", 0.72, 1.2)
        if it.sight:
            self._words(f, it.sight.capitalize(), 0.72, 1.2)
            return self._words(f, "Grip it, to work on it again" if self.stage is not None else
                               f"{'A' if pad else 'E'}: work on it again", 0.80, 0.9, 0.8)
        if self.stage is None:
            if it.by_bench(self.at):
                self._words(f, f"{'A' if pad else 'E'}: to work at the bench", 0.90, 1.0)
        elif it.bench.tip is None and not it.bench.log:
            self._words(f, "Trigger: the tool.  Grip: take hold of the piece, with both hands to make it bigger", 0.80,
                        0.9, 0.8)

    def _window(self, f, title, wide=30, high=0.0):
        em, F = imgui.get_font_size(), imgui.WindowFlags_
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(f.width * 0.94, em * wide), f.height * high), imgui.Cond_.always)
        imgui.begin(title + "###hub", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings)
        return em

    def _menu(self, f):
        em = self._window(f, "The hub", 34, 0.86)
        if imgui.button("Go on", (-1, em * 2.2)):
            self.menu_open = False
        if imgui.button("Your bag", (-1, em * 1.9)):
            self.menu_open, carried.showing = False, True
        n = len(self.meet.friends)
        if imgui.button("Friends" if not self.meet.on else f"Friends: {n} here" if n else "Friends: nobody yet",
                        (-1, em * 1.9)):
            self.friends = True
        imgui.text("The worlds: a touch, and you're in")
        go = None
        if imgui.begin_child("worlds", (0, -em * (7.4 if vr.stage(self.view) else 2.8)), True):
            for i, w in enumerate(self.worlds):
                if imgui.button(f"{w.title}##{i}", (-1, em * 1.9)):
                    go = i
        imgui.end_child()
        if vr.stage(self.view) is not None:
            vr.likes()
        if imgui.button("Leave the hub", (-1, em * 2.2)):
            self.running = False
        imgui.end()
        if go is not None:
            arch = self.house.arches[go] if go < len(self.house.arches) else None
            self.go(self.worlds[go], arch)

    def _pane(self, f):
        """A program that talks, or has windows: on a page of its own, till it's put away."""
        headset, p = vr.stage(self.view) is not None, self.pane
        p.step()
        if self.run.vr and self.run.ready:               # (it's one to be in, after all)
            p.close()
            self.pane, self.report, self.mode = None, None, "going"
            return
        over = self.run.term.over
        if over is not None and ("Traceback" in self.run.error or not over and (self.seated or not self.run.said)):
            return self._told()                          # (a mistake has its own page; the desk, the rest)
        gap = 0.0 if headset else f.height * 0.04
        em = max(15.0, min(f.height / 36, f.width / 60))
        if p.window((gap, gap, f.width - 2 * gap, f.height - 2 * gap), em, headset):
            self._told()

    def _key(self, e):
        """The computer's own keyboard, for whatever's on that page."""
        if self.pane is not None and self.report == "says" and self.stage is None:
            self.pane.key(e)

    def _report(self, f):
        """What a world said, or why it stopped."""
        if self.report == "says":
            return self._pane(f)
        world, text = self.report
        em = self._window(f, world.title, 44, 0.8)
        if "Traceback" in text:
            imgui.text_wrapped(f"{world.title} stopped with a mistake in its program. The last line says what:")
        if imgui.begin_child("said", (0, -em * 2.8), True):
            imgui.text_wrapped(text[-6000:])
        imgui.end_child()
        half = (imgui.get_content_region_avail()[0] - em * 0.5) / 2
        fix = "Traceback" in text
        if imgui.button("Go on", (half if fix else -1, em * 2.2)):
            self._told()
        if fix:
            imgui.same_line()
            if imgui.button("Open it on the computer", (-1, em * 2.2)):
                self.desk.app.open(world.path)
                self.desk.app.told(text, True)
                self._told()
                self.sit()
        imgui.end()

    def _told(self):
        """That's been read: and a world that only talks is over."""
        if self.report != "says":
            self.report = None
            return
        ended = self.run.term.over is not None and not self.run.error
        self._arrive()
        if ended or self.report is not None and "Traceback" not in self.report[1]:       # (it's been read already)
            self.report = None

    def sound(self, name, volume=0.5, pitch=1.0):
        try:
            procgen.play(name, volume, pitch)
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop
            pass

    def close(self):
        self.meet.close()
        if self.armed:
            self._pack()
        self.shop.close()
        self.tv.off()
        self.arcade.off()
        if self.pane is not None:
            self.pane.close()
        if self.run is not None:
            self.run.close()
            self.run = None


def play(folder=None, title="Andopy: the hub"):
    """Opens the hub, and stays till it's left."""
    view = gl.window(title)
    hub = Hub(view, worlds.Shelf(folder))
    try:
        gl.run(view, hub.frame)
    finally:
        hub.close()


if __name__ == "__main__":
    play(os.environ.get("ANDOPY_WORLDS"))
