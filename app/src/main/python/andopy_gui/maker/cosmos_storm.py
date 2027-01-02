"""Going over with the marines, for cosmos_game.Voyage: the pod you fly, the fight aboard (mode "raid"; its rules are
procibattle.storming's), and the end of it all if you fall there.

    game.go_along()                          # to the target: asked twice, for it can't be undone
    game.storm_in()                          # into the station you're docked at, from the Marauder: asked twice too
    game.go_home()                           # out through the pod's door, or up the ramp
    game.committed                           # whether you're out there now: nothing's saved till you're back
    game.slain                               # who had the better of you, in state "slain": it's over for good
    game.finished(by); game.farewell(f)      # for a game: throw the save away; what to do next (ImGui buttons)
"""
import math
import random

import numpy as np

from andopy_gui import hud, imgui, rumble, scene
from procibattle import deepspace as ds, outland as O, skirmish, storming as S

WHITE, GOLD, RED, BLUE = (238, 244, 248), (255, 214, 120), (255, 110, 84), (130, 200, 255)
GREEN = (140, 240, 170)
AGAIN = 5.0  # seconds to say it twice in


class Storm:
    """For Voyage."""
    slain = ""

    def _calm(self):
        """As a game starts."""
        self.slain, self.dare, self.tracers, self.rooms = "", 0.0, [], None

    # ------------------------------------------------------------------ what a game says
    def finished(self, by):
        """You've died where nobody will find you: a game throws its save away."""

    def farewell(self, f):
        """ImGui buttons on the last page: ways on."""

    # ------------------------------------------------------------------ over there
    @property
    def committed(self):
        return self.sc is not None and (self.sc.podded or self.mode in ("raid", "race"))

    def can_go_along(self):
        sc = self.sc
        return not sc.podded and not sc.docked and sc.boardable(sc.movers.get(sc.target)) == ""

    def go_along(self, sure=False):
        """You take a pod over to the target yourself (or to your marines, who're at it already): whether you're off."""
        sc = self.sc
        late = sc.may_join()
        if not late and not self.can_go_along():
            self.say(sc.boardable(sc.movers.get(sc.target)) or "Nothing to board here")
            self.sound("ui_error", 0.3)
            return False
        if not sure and self.t > self.dare:
            self.dare = self.t + AGAIN
            self.say(f"{self.along_key()} again, to go yourself. Die in there and it's over: save and all", AGAIN)
            self.sound("alarm", 0.25, 0.8)
            return False
        self.dare = 0.0
        self.save()
        if (sc.join_raid() if late else sc.go_along()) is None:
            return False
        if self.state == "menu":
            self.shut()
        self._moved()
        self.view = "cockpit"
        self.say("Your pod. Get hold of her hull, and hang on", 4.0)
        self.sound("missile_launch", 0.4, 0.7)
        self.did("raid")
        return True

    def storm_in(self, sure=False):
        """Down the Marauder's ramp, into the station you're docked at: whether you're off."""
        sc = self.sc
        why = sc.may_storm()
        if why is None:
            return False
        if why:
            self.say(why)
            self.sound("ui_error", 0.3)
            return False
        p = self.u.places[sc.docked]
        if not sure and self.t > self.dare:
            self.dare = self.t + AGAIN
            self.say(f"P again, to board {p.name}. They'll never forgive it, and if you die in there it's over", AGAIN)
            self.sound("alarm", 0.25, 0.8)
            return False
        self.dare = 0.0
        self.save()
        if self.state == "menu":
            self.shut()
        self._dim(self._down_the_ramp, "The ramp")
        return True

    def _down_the_ramp(self):
        sc = self.sc
        if sc.may_storm() != "":
            return None
        p = self.u.places[sc.docked]
        m = self._station_model(p)
        if m is None or m.interior is None or self._out() is False:
            return False
        at = self.deck.at
        self.deck = sc.storm_within(m.interior, at, self._hull_shape(p, m))
        self.rooms, self.mode, self.near, self.talking = m, "raid", None, None
        self.view, self.tracers = "eyes", []
        self.sound("door_slam", 0.6, 0.6)
        self.sound("alarm", 0.4, 0.9)
        self.shake = 0.6
        rumble.pulse(0.3, 0.6)
        self.say("Go! Find who commands", 3.0)
        self.did("raid")
        self.did("storm")
        self.did("ramp")
        return None

    def _hull_shape(self, p, m):
        """A function: whether a place on the hangar's floor is where your ship stands (cosmos_game's _in_ship, asked
        for far more often)."""
        if self.sc.alongside(p):
            return None
        x, _, z, _ = skirmish.SHAPES[p.kind]["pads"][self._berth(p)]
        (a, _, b, c), _, (d, _, e, g), _ = m.made.frame.tolist()
        long = self.sc.ship.spec["long"]
        w, h = 1 / (long * 0.15 + 0.4), 1 / (long * 0.42 + 0.4)
        c, g = (c - x) * w, (g - z) * h
        a, b, d, e = a * w, b * w, d * h, e * h
        return lambda at: (a * at[0] + b * at[1] + c)**2 + (d * at[0] + e * at[1] + g)**2 < 1.0

    def along_key(self):
        return "Scan and Use" if self.ctl.pads.active else self.press("p", "P", "GO TOO")

    def _in_pod(self):
        """In a pod: what your keys do besides flying it."""
        c, sc = self.ctl, self.sc
        r = sc.raid
        if c.tap("t"):
            self._pick()
        if c.tap("x"):
            sc.ship.assist = not sc.ship.assist
        if (c.tap("n") or "g" in self.hits) and r is not None and (r.you or r.joining) and sc.clamped is None:
            sc.auto = None if sc.auto else ("pod", r.id)
            self.say("The pod finds its own way" if sc.auto else "You have the pod")
            self.sound("ui_confirm", 0.35)
        if c.tap("f") or "i" in self.hits:
            m = sc.boards()
            if sc.clamped is not None or m is None:
                if self.t > self.dare:
                    self.dare = self.t + AGAIN
                    self.say("Again, to call it off and go home" if sc.craft_waits() else "Nobody's near", AGAIN)
                else:
                    self.go_home()
            else:
                self._claim(m)

    def _storm_key(self):
        """(What's there to be made, a place's id or a Mover) of what you're boarding, or None."""
        sc, u = self.sc, self.u
        if sc.rampage == "mutiny":
            return ("aboard", u.ship.kind, u.ship.style), sc
        if sc.stormed or sc.rampage:
            p = u.places[sc.stormed or sc.docked]
            return ("station", p.kind, p.looks, p.seed % 3, 1.0), p
        i = sc.clamped[0] if sc.clamped is not None else None
        p = u.places.get(i) if isinstance(i, str) else None
        m = None if p else sc.movers.get(i)
        if m is not None and m.fort:
            p = u.places.get(m.fort)
        if p is not None:
            return ("station", p.kind, p.looks, p.seed % 3, 1.0), p
        if m is None:
            return None
        return ("aboard", m.kind, sc.style_of(m)[0]), m

    def boards_station(self):
        """The id of the station you're fighting in, or "" if it's a ship."""
        got = self._storm_key()
        return got[1].id if got is not None and got[0][0] == "station" else ""

    def storm_model(self):
        """The Model of the rooms you're fighting in (it's asked for if it isn't there), or None."""
        if self.mode == "raid" and self.rooms is not None:
            return self.rooms
        got = self._storm_key()
        if got is None:
            return None
        return self._station_model(got[1]) if got[0][0] == "station" else self.pic.store.get(got[0], 0.0)

    def storm_frame(self):
        """(their matrix in the ship's or station's axes, how that lies, where it is from your pod)."""
        (what, *_), o = self._storm_key()
        m = self.storm_model()
        if what == "station":
            return m.made.frame, self.sc.turned(o), self.sc.rel(o.at)
        return m.interior.frame, o.ship.q, self.sc.rel(o.ship.at)

    def _go_in(self):
        """The pod's door opens."""
        sc = self.sc
        if sc.raid is None or not sc.raid.you or sc.clamped is None:
            return None
        m = self.storm_model()
        if m is None or m.interior is None:
            return False  # (in a moment)
        o = self._storm_key()[1]
        side = o.owner if hasattr(o, "owner") else o.side
        self.deck = sc.go_in(m.interior, side)
        self.rooms = m
        self.mode, self.house, self.near, self.talking = "raid", None, None, None
        self.view, self.stride, self.tracers = "eyes", False, []
        self.sound("door_slam", 0.6, 0.7)
        self.sound("explosion", 0.3, 1.5)
        self.shake = 1.0
        rumble.pulse(0.4, 0.8)
        self.say("The door's down. Go", 2.5)
        self.did("storm")
        return None

    def _din(self, i, what):
        """The marines at it, inside somebody's hull (or, when you're in there with them, on her other decks)."""
        m, blast = self.sc.movers.get(i), what == "blast"
        within = self.mode == "raid"
        if m is None and not within:
            return
        far = 0.0 if within else ds.size(self.sc.rel(m.ship.at))
        if self.mode == "foot" or far > 12000:
            return
        self.sound("blast_muffled" if blast else "blaster_muffled", (0.5 if blast else 0.34) / (1 + far / 2500),
                   random.uniform(0.85, 1.15), at=None if within else self.afar(m))
        if blast:
            if m is not None:
                self.pic.shudder(m)
            if within:
                self.shake = max(self.shake, 0.5)
                rumble.pulse(0.2, 0.3)

    def go_home(self):
        """Back through the pod's door, or up the ramp, to your own ship."""
        inside, won = self.sc.stormed, self.deck is not None and self.mode == "raid" and self.deck.over == "won"
        if inside and not won:  # (she's away before they can shut the doors)
            self.sc.go_home()
            self.dare, self.near, self.tracers = 0.0, None, []
            self._leave()
            self.say("Get us out of here", 3.0)
            self.save()
            return True
        c = self.sc.go_home()
        if c is None:
            return False
        self.dare, self.near, self.tracers = 0.0, None, []
        if inside:
            self._board()
            self.say(f"Back aboard the {c.name}", 3.0)
            self.save()
            return True
        self._moved()
        self.view = "chase"
        self.say("There's only the pod left to you" if self.sc.podded else f"Back aboard the {c.name}", 3.0)
        self.sound("lever", 0.4, 0.8)
        if not self.sc.podded:
            self.save()
        return True

    def _take_helm(self):
        c = self.sc.take_helm()
        if c is None:
            return
        self._moved()
        self.view, self.near, self.tracers = "cockpit", None, []
        self.say(f"You have the {c.name}", 3.0)
        self.sound("engine_jet", 0.4, 0.8)
        self.save()

    def _slain(self, by):
        """That's all."""
        if self.slain:
            return
        self.slain, self.state, self.fade = by or "The dark", "slain", 1.0
        self.line, self.then, self.wait = None, None, ""
        self.radio.stop()
        self.sound("fail", 0.6, 0.8)
        rumble.play("fail")
        self.finished(self.slain)

    def end_page(self, f):
        """The last page, in state "slain"."""
        u, you = self.u, self.u.you
        self.window(f, "That's all###slain", 520, 0.42)
        imgui.text_wrapped(f"You fell aboard {self.slain}, with your marines round you. Nobody in there was going to "
                           "carry you to a harbour.")
        imgui.spacing()
        self_made = sum(c.kind not in (S.POD, "suit") for c in you.ships)
        seen = sum(s.seen for s in u.systems)
        imgui.text_wrapped(f"{u.time / 3600:.1f} hours out, {seen} system{'s' * (seen != 1)} seen, "
                           f"{self_made} ship{'s' * (self_made != 1)}, and {you.money:,.0f} credits nobody will claim.")
        imgui.spacing()
        self.farewell(f)
        imgui.end()

    # ------------------------------------------------------------------ your hands, in there
    def _raiding(self, dt):
        c, d = self.ctl, self.deck
        dx, dy = self._turning()
        x, z = self._moves()
        if "d" in self.hits:
            self.running = not self.running
        d.yaw = math.remainder(d.yaw - dx, 2 * math.pi)
        d.pitch = max(-1.3, min(1.3, d.pitch - dy))
        run = c.down("shift_l", "shift_r") or self.running and c.touch
        was = d.at
        self._stride((x, z), dt, run)
        if d.shut is not None and d.shut(d.at) and not d.shut(was):
            d.at = was
        g = O.foot(self.u)
        if c.wheel or c.tap("x") and 1 not in self.climb.took or "g" in self.hits:
            g["gun"] = g["guns"][(g["guns"].index(g["gun"]) + (1 if c.wheel <= 0 else -1)) % len(g["guns"])]
            self.sound("equip", 0.25, 1.4)
        for i, k in enumerate("1234"):
            if c.tap(k) and i < len(g["guns"]):
                g["gun"] = g["guns"][i]
        if c.tap("h") and 0 not in self.climb.took or "b" in self.hits:
            self.heal()
        self.acts["fire"] = self.kit.armed and self._shoots("a", 1)
        self.bag.step(dt, self._shoots("a", 1))
        if c.tap("g"):
            self.kit.throw()
        self.near = d.near()
        if c.tap("e", "f") or "i" in self.hits:
            if self.sc.rampage:
                pass
            elif self.near == "helm":
                self._dim(self._take_helm)
            elif self.near == "pod":
                if d.over == "won":
                    self._dim(self.go_home)
                elif self.t > self.dare:
                    self.dare = self.t + AGAIN
                    self.say("Again, to fall back: everybody out", AGAIN)
                else:
                    self._dim(self.go_home)

    def _raid_goes(self, dt):
        """The fight, a moment of it."""
        d = self.deck
        d.shoot(dt, self.acts.get("fire", False))
        self._deck_goes(dt)
        for q in self.tracers:
            q[3] -= dt
        self.tracers = [q for q in self.tracers if q[3] > 0]
        for e in d.take():
            k = e[0]
            if self._body_event(e):
                continue
            if k == "shot":
                self._shot(*e[1:])
            elif k in ("loosed", "stopped", "spent"):
                self._in_the_way(e, self.aboard)
            elif k == "hit":
                self.hit, self.kill = 1.0, False
            elif k == "boom":
                self._bursts(*e[1:])
            elif k == "fell":
                if e[4]:
                    self.hit, self.kill = 1.0, True
                self.sound("hurt", 0.2, 0.8)
            elif k == "hurt":
                self.shake = 0.6
                self.sound("hurt" if e[2] > 0 else "shield_hit", 0.4)
                rumble.pulse(0.15, 0.5 if e[2] > 0 else 0.25)
            elif k == "got":
                self.note(f"+{e[2]:.0f} cells")
                self.sound("pickup", 0.25)
            elif k == "empty":
                self.sound("ui_error", 0.25)
                self.say("No cells left: there'll be some on whoever's down", 1.6)
            elif k == "chief":
                self.say(f"{e[1]} is down. They're giving up", 4.0)
                self.sound("quest_complete", 0.4)
            elif k == "yield":
                self.say(f"The last {e[1]} give up" if e[1] > 1 else "The last of them gives up", 3.0)
            elif k == "won":
                self.sound("level_up", 0.45)
                if self.sc.rampage:
                    self._loose_over()
                    return
            elif k == "slain" and self.sc.rampage:
                self._loose_over()
                return
            elif k == "slain":
                self._slain(e[1])
                return

    def _in_the_way(self, e, there):
        """A shot that can be seen coming (procibattle.warding): it's fired, or met, or it's come to nothing."""
        k, at = e[:2]
        who = self.land if self.mode == "foot" else self.deck
        far = math.dist(at, who.eye())
        if k == "loosed":
            self.sound("laser", 0.3 / (1 + far / 15), random.uniform(0.85, 1.0), at=there(at))
        elif k == "stopped":
            self.sound("ricochet", 0.45, 1.3 if e[2] == "parry" else 0.95, at=there(at))
            rumble.pulse(0.06, 0.5)
        if k != "loosed":
            many, c = {"parry": 14, "block": 9}.get(e[2] if k == "stopped" else "", 5), (1.0, 0.8, 0.45)
            if self.mode == "foot":
                self.pic.dirt.burst(at, many, 3.0, c, 0.04, 0.3)
            else:
                for _ in range(many):
                    way = ds.unit([random.gauss(0, 1) for _ in range(3)])
                    self.tracers.append([ds.add(at, way, 0.05), ds.add(at, way, random.uniform(0.1, 0.3)), c,
                                         random.uniform(0.06, 0.14)])

    def _bursts(self, at, wide):
        """A grenade's gone off in there."""
        for _ in range(26):
            way = ds.unit([random.gauss(0, 1), abs(random.gauss(0.3, 0.8)), random.gauss(0, 1)])
            far = wide * random.uniform(0.25, 0.7)
            self.tracers.append([at, ds.add(at, way, far), (1.0, random.uniform(0.4, 0.7), 0.2),
                                 random.uniform(0.08, 0.14)])
        far = math.dist(at, self.deck.eye())
        self.shake = max(self.shake, 1.2 / (1 + far / 4))
        rumble.pulse(0.25, min(1.0, 3 / (1 + far)))
        self.sound("small_explosion", 0.8 / (1 + far / 25), 0.9, at=self.aboard(at))

    def _shot(self, a, b, whose, _hit):
        """A shot in there: a streak, a spark and a noise."""
        gun, mine = O.foot(self.u)["gun"], whose == "you"
        d = self.deck
        if mine:
            c, s = math.cos(d.yaw), math.sin(d.yaw)
            a = a[0] - c * 0.2 + s * 0.5, a[1] - 0.18, a[2] + s * 0.2 + c * 0.5
            self.kick = 1.0
            rumble.pulse(0.05, 0.2)
        self.tracers = self.tracers[-60:] + [[a, b, (1.0, 0.45, 0.2) if whose == "theirs" else (0.45, 0.8, 1.0), 0.14]]
        far = math.dist(a, d.eye())
        name = {"scatter": "gunshot", "lance": "plasma_bolt"}.get(gun, "laser") if mine else "laser"
        self.sound(name, 0.3 / (1 + far / 12), 1.2 if mine and gun == "pistol" else random.uniform(0.85, 1.0),
                   at=None if mine else self.aboard(a))

    # ------------------------------------------------------------------ what's written on it
    def _hud_pod(self, dl, f, k):
        """In a pod: how near you are, and how fast."""
        sc, r = self.sc, self.sc.raid
        w, h = f.width, f.height
        if r is None or not (r.you or r.joining):
            return False
        m = sc.movers.get(r.id)
        if m is None:
            return False
        if sc.clamped is not None:
            v = max(0.0, r.left)
            text = f"Cutting in: {v:.0f} s" if r.state == "breach" else "Going in" if r.joining else \
                "Holding on, till the others are there"
            hud.text(dl, (w / 2, h * 0.64), GOLD, text, 20 * k, centre=True)
            if r.state == "breach":
                hud.bar(dl, (w / 2 - 110 * k, h * 0.68, w / 2 + 110 * k, h * 0.68 + 7 * k),
                        1.0 - v / max(1.0, self._cut(r)), colour=(255, 170, 80))
            self.prompt(dl, f"{self.press('f', 'F', 'USE')} twice: call it off", k, (160, 182, 196))
            return True
        fast = ds.size(ds.sub(sc.ship.vel, m.ship.vel))
        near = ds.size(sc.rel(m.ship.at)) < m.long + 700.0
        if near:
            hud.text(dl, (w / 2, h * 0.64), RED if fast > S.GENTLE else GREEN,
                     f"{'Too fast to get hold' if fast > S.GENTLE else 'Gently'}: {fast:.0f} m/s, "
                     f"{S.GENTLE:.0f} at the most", 16 * k, centre=True)
        self.prompt(dl, f"Fly into the {ds.called(m.kind)}'s side      {self.press('n', 'N', 'AUTO')}: "
                    f"{'take the pod' if sc.auto else 'let it find the way'}" + (
                        f"      {self.press('f', 'F', 'USE')}: back aboard" if sc.boards() is not None else ""), k)
        return True

    def _cut(self, r):
        if getattr(self, "cutting", (None, 0))[0] is not r:
            self.cutting = r, r.left
        return self.cutting[1]

    def _hud_raid(self, dl, f, k):
        w, h, d = f.width, f.height, self.deck
        g = O.foot(self.u)
        y = h - 62 * k if not self.ctl.touch else 6 * k
        x = self.low(k)
        for label, v, c in self.body_bars():
            self.bar(dl, x, y, 120 * k, v, c, label, k)
            y += 15 * k
        pack = self.u.you.pack
        text = f"{self.bag.name()}   {pack.get('cell', 0)} cells   " \
            f"{pack.get('medkit', 0)} medkits   {pack.get('grenade', 0)} grenades"
        tw = imgui.calc_text_size(text)[0] * 15 * k / max(1.0, imgui.get_font_size())
        right, yy = self.right(k), h - 40 * k
        if self.ctl.touch:
            right, yy = self.btn["h"].rect()[0] - 10 * k, 14 * k
        hud.text(dl, (right - tw, yy), WHITE, text, 15 * k)
        text = f"{d.yours_left} of yours, {d.theirs_left} of theirs" if not d.over else (
            "It's yours" if self.sc.stormed else "She's yours")
        tint = GOLD
        if self.sc.rampage:
            text, tint = self._hud_loose(dl, f, k)
        tw = imgui.calc_text_size(text)[0] * 14 * k / max(1.0, imgui.get_font_size())
        hud.text(dl, (right - tw, yy + 18 * k), tint, text, 14 * k)
        got = self.deck_model(self.pic.store)
        if got is not None:
            B = got[1]
            at = lambda x, y, z: (B @ np.array([x, y, z, 1.0]))[:3]  # noqa: E731
            for o in d.up("yours"):
                x, y, ok = self.spot(f, at(o.at[0], o.y + 2.05, o.at[1]))
                if ok and math.dist(o.at, d.at) < 40:
                    dl.add_triangle_filled((x - 4 * k, y - 5 * k), (x + 4 * k, y - 5 * k), (x, y),
                                           hud.col(GREEN, 0.85))
            if self.sc.rampage:
                o = d.wolf
                self.pointer(dl, f, at(o.at[0], o.y + 1.4, o.at[1]), o.name, RED, k, edge=True, sizes=5)
            else:
                self.pointer(dl, f, at(d.door[0], d.y + 1.2, d.door[1]), "Ramp" if self.sc.stormed else "Pod",
                             BLUE, k, edge=bool(d.over), sizes=5)
            if d.chief is not None and d.chief.down < 0 and not d.over:
                o = d.chief
                self.pointer(dl, f, at(o.at[0], o.y + 1.4, o.at[1]), f"{o.name}, commanding", GOLD, k, edge=True,
                             sizes=5)
            if d.over and self.sc.prize:
                s = next((s for s in d.spots if s.what == "helm"), None)
                if s is not None:
                    self.pointer(dl, f, at(s.at[0], d.y + 1.2, s.at[1]), "Helm", GOLD, k, sizes=5)
        hud.crosshair(dl, scene.middle(w, h), "dot" if self.view != "eyes" else "cross", 5 * k + 6 * k * self.kick,
                      size=6 * k)
        hud.hit_marker(dl, scene.middle(w, h), self.hit, self.kill, 11 * k)
        if g["health"] < 35 and not d.over:
            hud.text(dl, (w / 2, h * 0.62), RED, "You're badly hurt" + (
                f"   {self.press('h', 'H', 'HEAL')}: medkit" if pack.get("medkit") else ""), 15 * k, centre=True)
        self._hud_seen(dl, f, k, got[1] if got is not None else None)
        if self.sc.rampage:
            return
        if self.near == "helm":
            self.prompt(dl, f"{self.press('e', 'E', 'USE')}: take her helm yourself", k)
        elif self.near == "pod":
            self.prompt(dl, f"{self.press('e', 'E', 'USE')}: " + (
                "back to your own ship" if d.over else "fall back, and everybody with you"), k)


__all__ = ["Storm"]
