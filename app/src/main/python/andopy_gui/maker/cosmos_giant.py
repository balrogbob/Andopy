"""Mechs the size of ships in a space game: seeing them, flying and walking them, and letting them fall on planets.

Giantry is a part of cosmos_view.Picture, Strider of cosmos_game.Voyage. The rules are procibattle.colossus.
"""
import math
import random

import numpy as np

from andopy_gui import imgui, rumble
from andopy_gui.maker import cosmos_menu
from andopy_gui.maker.cosmos_art import matrix
from procibattle import citycars
from procibattle import colossus as C
from procibattle import deepspace as ds
from procibattle import genome, genomeships
from procibattle import mechs as R
from procibattle import prometheus
from procibattle.hifi import giants
from procibattle.hifi.geo import place

add, cross, sub, mul, dot, unit, size = ds.add, ds.cross, ds.sub, ds.mul, ds.dot, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
OURS = (255, 130, 190)
WEARS = {"shoulder.l": "naval missiles", "shoulder.r": "naval gun", "chest": "naval lance", "hand.r": "naval gun"}
JETS = {"grown": (0.5, 1.2, 0.4), "aumbrel": (1.0, 0.8, 0.5), "cut": (0.9, 0.5, 1.3), "patched": (1.3, 0.6, 0.25)}


class Giantry:
    """What a Picture has of them."""

    def _walker(self, kind, style, M, far, power, standing, swing, burn, own):
        """One, in space or stood on the ground: its middle is at M. None when it isn't there to be drawn yet."""
        kind = ds.base(kind)
        long = ds.spec_of(kind)["long"]
        who = giants.who(kind, style)
        m = self.mech_model("colossus", who, 1.0 if own else self.much(long, far))
        if m is None or "body" not in m.things:
            return None
        made = m.made
        G = M @ place((0.0, -made.height * 0.5, 0.0))
        t = self.time + (hash((kind, style)) % 7)
        if standing:
            pose = made.pose(arms=0.0, time=t)
        else:
            hit = swing / (C.BLOWS[kind][1] * 0.5) if swing is not None else 0.0
            pose = made.pose(air=1.0, arms=0.55, lean=(0.10 + 0.32 * min(1.0, power), 0.05 * math.sin(t * 0.5)),
                             swing=hit if 0 < hit < 1 else 0.0, time=t)
        row = m.things["body"], G, pose
        self.outs.append(row + ({"burn": burn}, ) if burn else row)
        if far < long * 14:
            s = made.scale
            for mount, w in WEARS.items():
                g = self.store.get(("mech gun", w, who, False), 3.5) if mount in made.mounts else None
                if g is not None and "body" in g.things:
                    self.outs.append((g.things["body"], G @ made.at(pose, mount) @ np.diag([s, s, s, 1.0])))
        if power > 0.02 and not standing:
            c = (1.3, 0.4, 0.8) if who == "genome" else JETS.get(style, (0.4, 0.65, 1.3))
            for bone, at, way, r in made.jets:
                a = (G @ np.array([*made.spot(pose, made.names[bone], at), 1.0]))[:3]
                w = unit(tuple(G[:3, :3] @ pose[bone][:, :3] @ np.asarray(way, float)))
                k, r = power * (0.92 + 0.08 * math.sin(self.time * 40 + at[0])), r * made.scale
                self.glow.dot(a, r * 1.8, mul(c, k))
                self.glow.streak(a, add(tuple(a), w, r * (3.0 + 9.0 * k)), r * 0.8, mul(c, 0.7 * k))
                self.glow.streak(a, add(tuple(a), w, r * (1.0 + 4.0 * k)), r * 0.4, mul((1.0, 1.0, 1.1), k))
        return m

    # ------------------------------------------------------------------ and a car
    def _car(self, game):
        """(Model, where it is and how it's turned on the planet's axes: a 4x4 matrix) of the car you drive, or None."""
        land, q = game.land, game.land.mech
        c = game.u.craft(q["craft"])
        m = self.store.ship(c.kind, c.style, c.paint, 1.0) if c is not None else None
        if m is None or "body" not in m.things:
            return None
        up, s = land.up, R.spec(q["kind"], q["who"])
        off = size(land.p) - land.R - land._under_car(up)
        low = max(0.0, 1.0 - off / 4.0)
        d = up
        if low > 0 and not (land.sea and land.high(up) < 0):
            d = unit(add(mul(up, 1.0 - low), land.slope(up, 3.5), low))
        z = unit(sub(land.hips, mul(d, dot(land.hips, d))))
        P = np.eye(4)
        P[:3, 0], P[:3, 1], P[:3, 2] = cross(d, z), d, z
        rise = dot(land.vel, up)
        P = P @ place(pitch=-max(-14.0, min(24.0, rise * 1.1)) + 1.2 * math.sin(self.time * 1.3) * low,
                      roll=max(-24.0, min(24.0, math.degrees(getattr(land, "tilt", 0.0)) * min(1.0, land.speed / 30))))
        P[:3, 3] = add(land.p, up, -m.made.foot + 0.03 * math.sin(self.time * 2.1))
        return m, P, min(1.0, 0.1 + land.speed / s.speed[1]), low

    def _car_seen(self, P):
        T, eye, scale = self.on
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = T[:3, :3] @ P[:3, :3] * scale, T[:3, :3] @ (P[:3, 3] - eye) * scale
        return M

    def _car_cab(self, game):
        got = self._car(game)
        if got is None or self.on is None or "tub" not in got[0].things:
            return None
        M = self._car_seen(got[1])
        return M, [(got[0].things["tub"], M)], None

    def _your_car(self, game, land):
        """For _your_mech: it's a ship, and drawn as one."""
        got = self._car(game)
        if got is None:
            return
        m, P, power, low = got
        M, c = self._car_seen(P), game.u.craft(land.mech["craft"])
        burn = (1.0, 0.8, 0.6, 0.4) if self.quiet.get("mech", 0) > self.time else None
        self.ship_at(c.kind, c.style, c.paint, M, float(np.linalg.norm(M[:3, 3])), power, burn=burn, own=True)
        nose = m.made.guns[0] if m.made.guns else (0.0, 0.0, m.made.long * 0.5)
        self.muzzles = {"nose": tuple(map(float, (P @ np.array([*nose, 1.0]))[:3]))}
        if land.guarded > 0:
            self._globe(tuple(M[:3, 3]), m.made.long * 0.62, mul((1.0, 0.3, 0.55), 0.55 * land.guarded), 7)
        if low > 0.2 and land.speed > 8 and random.random() < 0.7:  # what it blows out from under itself
            wet = land.sea and land.high(land.up) < 0
            a = add(land.p, land.hips, -2.0)
            for e in (-1, 1):
                self.dirt.one(add(a, cross(land.hips, land.up), e * 1.2),
                              add(mul(land.up, 1.6), [random.gauss(0, 0.8) for _ in range(3)]),
                              (0.55, 0.62, 0.68) if wet else (0.30, 0.26, 0.21), 0.35, 1.1, 0.5)

    def _in_clamps(self, game, c, M, far):
        """The ships that hang outside one of yours."""
        for i, o in enumerate(game.u.clamped_on(c)):
            if c.kind == prometheus.KIND:
                self._on_deck(o, M, far)
                continue
            p, q = C.hold_of(c.kind, i)
            self.ship_at(o.kind, o.style, o.paint, M @ matrix(q, p), far, 0.0, own=False)


class Strider:
    """What a Voyage has of them."""

    def _great_ones(self, dt, z):
        """For _fly, parked: the Chimera walks off as soon as it's told to go ahead (and their car drives). Whether it
        did."""
        sc, c = self.sc, self.u.ship
        if c.kind not in C.BOTH or z < 0.5 or not sc.ship.landed or not self.u.you.more.get("ship_way"):
            return False
        self._dim(self._walk_on)
        return True

    def _ahead_words(self):
        """For the prompt of a parked ship."""
        if self.u.ship.kind not in C.BOTH or not self.sc.ship.landed or not self.u.you.more.get("ship_way"):
            return ""
        word = "walk" if self.u.ship.kind == "chimera" else "drive"
        return f"{self.press('w', 'W', 'stick')}: {word}      "

    def _walk_on(self):
        c = self.u.ship
        kept = self.u.you.more["ship_way"]
        c.hull = self.sc.hull
        L = self._land_on(kept[1], tuple(kept[2:]))
        L.walls = self._hull_wall
        L.go_to(tuple(kept[2:]))
        L.ahead, L.vel, L.pitch = L._flat(self.sc.space.bodies[kept[1] + 1].inside(self.sc.ship.ahead)), ZERO, 0.0
        if L.walk_on(c) is None:
            return True
        if c.kind == genomeships.CAR:
            self.did("drive")
        self.view = "eyes" if self.view in ("cockpit", "eyes") else "chase"
        self.mode, self.deck, self.house, self.near, self.parked = "foot", None, None, None, False
        self.sound("lever", 0.4, 0.5 if c.kind == "chimera" else 1.0)
        return True

    def _walk_off(self, out=False):
        """It's a ship again: in the air it flies on, and on the ground it stands (out: and you get out of it)."""
        L, sc = self.land, self.sc
        ahead, vel = L.ahead, L.vel
        c, high = L.walk_off()
        b = sc.space.bodies[L.body + 1]
        way = tuple(self.u.you.more["ship_way"][2:])
        ground = max(L.high(way), 0.0 if L.sea else -1e9)
        sc.set_down(L.body, way, ground, self._tall())
        sc.hull, sc.ship.q = c.hull, ds.facing(b.outside(ahead), sc.ship.n)
        if high > 20.0:
            s = sc.ship
            self.u.you.more.pop("ship_way", None)
            s.at, s.landed, sc.landed = b.above(s.n, ground + self._tall() + high), False, ""
            s.vel = add(s.vel, b.outside(unit(vel, L.up)), size(vel))
            s.sense()
            self.mode, self.parked = "fly", False
            self.aim, self.lag, self.stride = [0.0, 0.0], None, False
            self.view = "cockpit" if self.view == "eyes" else self.view
            self.say(f"The {c.name} is flying", 2.0)
            self.sound("engine_jet", 0.4, 0.8)
        else:
            self._board()
            if out:
                self._out()
        return True

    # ------------------------------------------------------------------ let fall
    def droppable(self):
        """[a colossus of yours that could be let fall on the planet under you, now]."""
        u = self.u
        if self.may_go_down() is None:
            return []
        some = [c for c in u.aboard(u.ship) if c.kind == "colossus"]
        if u.ship.kind == "colossus" and self._stays_up() is not None:
            some.append(u.ship)
        return some

    def _stays_up(self):
        """A ship of yours near enough to be left in charge of up here."""
        for m in self.sc.movers.values():
            c = self.u.craft(m.craft) if m.craft else None
            if c is not None and c.kind != "colossus" and not c.hired and size(m.last) < 4.0e5:
                return c
        return None

    def let_fall(self, c):
        """Down it goes, with you inside; it isn't coming up again."""
        sc, u = self.sc, self.u
        if c not in self.droppable():
            return False
        if c is u.ship:
            o = self._stays_up()
            m = next(m for m in sc.movers.values() if m.craft == o.id)
            sc.movers.pop(m.id)
            o.order = "stay"
            sc._change(c, o, m.ship.at, m.ship.vel, m.ship.q)
            self._moved()
        q = u.set_foot(c)
        self.go_down(q)
        self.did("titan")
        return True

    def _page_giants(self):
        """For page_mechs: what there is to say about them."""
        u, ship = self.u, self.u.ship
        some = [c for c in u.you.ships if c.kind == "colossus"]
        if some:
            cosmos_menu.big("As tall as a ship")
            can = self.droppable()
            for c in some:
                host = u.craft(c.aboard)
                imgui.text(f"The {c.name}: {C.TRAITS.get(c.style, C.TRAITS['league'])[1].lower()}. " +
                           (f"In the {host.name}'s arms" if host else ""))
                if c in can:
                    imgui.push_id(f"fall{c.id}")
                    if imgui.button("Let it fall, with you inside"):
                        self.shut()
                        self._dim(lambda c=c: self.let_fall(c), "Down")
                    imgui.pop_id()
                    imgui.text_disabled("It can never be brought up again: a planet's pull breaks it in ten to twenty "
                                        "minutes.")
        c = next((c for c in u.you.ships if c.kind == "chimera"), None)
        if c is None:
            return
        cosmos_menu.big(f"The {c.name}")
        if genome.laid(c):
            left = max(0.0, c.hurt_at + ds.DAY - u.time)
            imgui.text_disabled(f"In pieces. Left alone, it's whole again in {left / ds.HOUR:.0f} hours.")
        imgui.text("What its shoulders fire at, by themselves:")
        for what, words in C.AIMS.items():
            if imgui.radio_button(words, u.turrets == what):
                u.turrets = what
                self.sound("ui_confirm", 0.3)
            imgui.same_line()
        imgui.new_line()
        if c is ship and self.parked and self.sc.ship.landed:
            imgui.text_disabled("Standing on the ground: go ahead, and it walks. Its jets take it up again.")

    # ------------------------------------------------------------------ what's happened, and what's on the glass
    def _giant_event(self, e):
        """Of space, and of the ground: whether it was one of these."""
        k, pic = e[0], self.pic
        if self._base_event(e):
            return True
        if k == "fist":
            _, i, p, kind = e
            r = ds.spec_of(kind)["long"] * 0.10
            pic.hit(p, 6.0)
            pic.sparks.burst(p, 40, r * 5.0, (1.0, 0.75, 0.4), r * 0.10, 1.0)
            pic.flash.append([p, r * 2.5, (1.0, 0.8, 0.5), 0.25, 0.25])
            far = size(p)
            self.sound("explosion", min(0.6, 900 / (400 + far)), 0.55, at=self.afar(p))
            if not i or far < 60:
                self.shake = max(self.shake, 1.0)
                rumble.pulse(0.3, 1.0)
            if not i:
                self.did("fist")
        elif k == "arm":
            pic.flash.append([e[1], 40.0, (1.5, 0.45, 0.75), 0.3, 0.3])
            pic.ray(e[1], add(e[1], e[2], 9000.0), (1.5, 0.45, 0.75), 5.0, 0.6)
            self.shake = max(self.shake, 0.9)
            self.sound("ray", 0.6, 0.5)
            rumble.pulse(0.4, 1.0)
        elif k == "lifts":
            if self.land.mech is e[1]:
                self._walk_off()
        elif k == "relieved":
            self.sc.new_ship()
            kept = self.u.you.more["ship_way"]
            self.sc.set_down(kept[1], tuple(kept[2:]), max(self.land.high(tuple(kept[2:])), 0.0 if self.land.sea else
                                                           -1e9), self._tall())
            self._pin()
            self.note(f"The {e[1]} is taken off to be left alone for a day; the {e[2]} is brought to you", False)
        elif k == "giant":
            self.sc.new_ship()
            self.sc.set_down(self.land.body, self.land.up, self.land.high(self.land.up), self._tall())
            self.note("Your old ship follows. This one walks, flies and lands: hold up to leave the ground")
        elif k == "gave way":
            self.note(f"The {e[1]} has given way under its own weight", False)
        else:
            return False
        return True

    def _hud_giant(self, q, line, y, k):
        """For _hud_mech: the line that's only theirs, at a height."""
        if q.get("ends"):
            t = max(0, int(q["ends"] - self.u.time))
            line(f"It holds for {t // 60}:{t % 60:02}", (255, 110, 84) if t < 60 else (255, 214, 120), y)
        elif q["kind"] in citycars.CARS:
            fly = q["kind"] in citycars.HOVER
            line(f"{self.land.speed * 3.6:.0f} km/h", (238, 244, 248), y)
            line("Hold up: it climbs" if fly else "Up: the brake", (160, 182, 196), y - 16 * k)
        elif q["kind"] == "car":
            line("Hold up: it flies", OURS, y)
        elif q["kind"] == "giant":
            t = self.land.arm_in()
            line(f"Arm cannon   {t:.0f} s" if t else "Arm cannon: ready", (160, 182, 196) if t else OURS, y)
            line(f"Shoulders: {C.AIMS[self.u.turrets].lower()}", (160, 182, 196), y - 16 * k)

    def _lines_giant(self):
        """For _hud_fly: [(text, big, colour)]."""
        c = self.u.ship
        if c.kind == "chimera":
            t = self.sc.arm_in()
            return [(f"Arm cannon {t:.0f} s" if t else "Arm cannon ready", 12, (160, 182, 196) if t else OURS),
                    (f"Shoulders: {C.AIMS[self.u.turrets].lower()}", 12, (160, 182, 196))]
        if c.kind == "colossus":
            m = self.sc.in_reach(0)
            return [(f"In reach: {m.name}", 13, (255, 214, 120))] if m is not None else []
        if genomeships.suit(c.kind):
            return [(f"Its arms round the {c.held.name}" if c.held else "Nothing in its arms", 12,
                     OURS if c.held else (160, 182, 196))]
        return []
