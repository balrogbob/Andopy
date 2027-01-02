"""Cyber cities in a space game: how a whole one's drawn, going in at its doors and up its lifts, its map, its shops,
the cars and homes to be had there, and the people worth knowing.

Skyline is a part of cosmos_view.Picture, Citizen of cosmos_game.Voyage. The rules are procibattle.cybercity (the plan),
citylife (who's about), citywork (jobs and stories), emporium (shops), lodgings (homes) and citycars; the looks are
procibattle.hifi.city, traffic and cityrooms.
"""
import math
import random

import numpy as np

from andopy_gui import hud, imgui, rumble
from andopy_gui.maker.cosmos_art import frame
from procibattle import citycars, citytales, cybercity, cybernetics, homes, mechs
from procibattle import deepspace as ds
from procibattle import outland as O
from procibattle.hifi import cityrooms, traffic
from procibattle.hifi.geo import place
from procibattle.lodgings import DAYS_GRACE

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
WHITE, DIM, GOLD, RED, BLUE = (238, 244, 248), (160, 182, 196), (255, 214, 120), (255, 110, 84), (130, 200, 255)
GREEN = (140, 240, 170)
HUES = {"towers": (70, 88, 120), "flats": (84, 78, 104), "market": (130, 92, 60), "works": (84, 80, 72),
        "park": (52, 104, 62), "plaza": (108, 108, 116), "villas": (88, 112, 88), "clinic": (170, 170, 180),
        "police": (60, 92, 170), "mega": (140, 88, 150), "port": (70, 112, 124), "den": (92, 48, 48)}
SIGNS = {"guns": "Weapons", "outfit": "Clothes and armour", "parts": "Ship parts", "food": "Food and medicine",
         "bar": "Bars", "cars": "Cars", "gear": "Tools and mechs", "home": "Flats", "villa": "Houses",
         "clinic": "Hospitals", "police": "Police", "office": "Offices", "mega": "Megabuildings"}
SELLS = {"guns": "arms", "outfit": "gear", "parts": "parts", "food": "food", "gear": "mechs"}
WARES = {"arms": "Weapons", "gear": "Gear", "parts": "Ship parts", "mechs": "Mechs", "food": "Food and medicine"}
CARLIKE = ("car", *citycars.CARS)
CITY = 6000.0  # as far as it's drawn (metres)


# --------------------------------------------------------------------------- how it's drawn
class Skyline:
    """What a Picture has of it."""
    _laid = None

    def _city_lay(self, p, R):
        """Where all of it goes, on the planet's axes, worked out once."""
        if self._laid is None or self._laid[0] != (p.id, R):
            from procibattle.citylife import Here
            w = Here(p, R)
            cells = list(w.c.cells.values())
            M = np.stack([self._city_put(w, *c.at, 0.0, 90.0 * c.turn) for c in cells])
            quarters = {}
            for i, c in enumerate(cells):
                quarters.setdefault((c.i // 3, c.j // 3), []).append(i)
            self._laid = (p.id, R), w, cells, M, quarters
        return self._laid

    @staticmethod
    def _city_put(w, x, z, y=0.0, turn=0.0):
        """A 4x4 matrix on the planet's axes, for something in a city at x, y, z, turned so many degrees."""
        d, s = w.way(x, z), w.turn(math.radians(turn))
        s = unit(sub(s, mul(d, dot(s, d))))
        return frame(cross(d, s), d, s, mul(d, w.R + w.high + y))

    def _seen(self, M):
        """From the planet's axes to the picture's: one matrix, or a stack of them."""
        T, eye, scale = self.on
        out = np.zeros_like(M)
        out[..., :3, :3] = T[:3, :3] @ M[..., :3, :3] * scale
        out[..., :3, 3] = (M[..., :3, 3] - eye) @ T[:3, :3].T * scale
        out[..., 3, 3] = 1.0
        return out

    def _city(self, game, p, dark):
        land = game.land
        _, w, cells, M, quarters = self._city_lay(p, land.R)
        eye = self.on[1]
        far = np.maximum(0.0, np.linalg.norm(M[:, :3, 3] - eye, axis=1) - 72.0)
        S = self._seen(M)
        k = max(0.5, self.detail)
        inside = game.city_part(p) if game.house else None
        km2 = p.has["city"]["km2"]
        for q, some in quarters.items():
            if float(far[some].min()) > 850.0 * k:
                m = self.store.get(("city far", p.seed, km2, *q, int(land.R)), 3.2)
                if m is not None and "body" in m.things:
                    self.outs.append((m.things["body"], self._seen(self._city_put(w, 0.0, 0.0)), {"macro": 60.0}))
                    continue
            for i in some:
                self._block(game, cells[i], S[i], float(far[i]) / k, dark, inside)
        m = self.store.get(("city roads", p.seed, km2, int(land.R)), 3.0)
        if m is not None and "body" in m.things:
            self.outs.append((m.things["body"], self._seen(self._city_put(w, 0.0, 0.0)), {"macro": 30.0}))
        if land.city is not None and land.city.p is p:
            self._traffic(game, land, dark)
        elif float(far.min()) < 2500:  # (you're flying over it)
            self._air_cars(land, w, dark)

    def _block(self, game, c, S, far, dark, inside):
        m = None
        if inside is not None and inside[0] == c.key:
            m = self.store.get(("city without", c.kind, c.var, inside[1]), 0.6)
        if m is None or "body" not in m.things:
            m = self.store.best(("city", c.kind, c.var), 0.5 if far < 130 else 0.2 if far < 430 else 0.05, 3.0)
        if m is None or "body" not in m.things:
            return
        self.outs.append((m.things["body"], S, {"macro": 18.0}))
        b = m.made
        if dark > 0.1 and far < 90:
            for at, hue, reach in b.lamps:
                p = (S @ np.array([*at, 1.0]))[:3]
                if float(p @ p) < 90.0**2:
                    self.lamps.append((p, mul(hue, 7.0 * dark), reach * 1.6))
        if far < 1600:
            for at, hue, blink in b.lights:
                if not blink or (self.time * 0.8 + at[0] * 0.13) % 1.0 < 0.3:
                    self.glow.dot((S @ np.array([*at, 1.0]))[:3], 0.4 + far * 0.0009, mul(hue, 0.6))

    # ------------------------------------------------------------------ its cars
    def _one_car(self, kind, paint, M, dark, lights=True, law=False, speed=9.0):
        """One of them, on the planet's axes."""
        M = self._seen(M)
        far = float(np.linalg.norm(M[:3, 3]))
        if far > 700:
            return
        much = 0.5 if far < 22 else 0.2 if far < 70 else 0.05
        m = self.store.best(("traffic", kind, 0 if kind in citycars.LAW else paint % 8), much, 3.4)
        if m is None or "body" not in m.things:
            return
        self.cars.add(len(self.outs))
        self.outs.append((m.things["body"], M))
        hover = kind in citycars.HOVER
        if lights and (dark > 0.1 or hover) and far < 400:
            for at, hue in m.made.lights:
                self.glow.dot((M @ np.array([*at, 1.0]))[:3], 0.16 + far * 0.0008, mul(hue, 0.35 + 0.4 * dark))
        if law:
            t = int(self.time * 5) % 2
            h = m.made.size[1 if len(m.made.size) < 3 else 2] + 0.1
            for i, hue in enumerate(((1.5, 0.15, 0.15), (0.2, 0.4, 1.8))):
                if i == t:
                    q = (M @ np.array([0.45 - 0.9 * i, h, -0.2, 1.0]))[:3]
                    self.glow.dot(q, 1.1, hue)
                    self.lamps.append((q, mul(hue, 1.2), 14.0))

    def _air_cars(self, land, w, dark):
        eye = tuple(map(float, self.on[1]))
        for kind, paint, x, y, z, yaw, _ in land.air_cars(420.0, int(36 * max(0.5, self.detail)), w, eye):
            self._one_car(kind, paint, self._city_put(w, x, z, y, math.degrees(yaw)), max(dark, 0.4))

    def _traffic(self, game, land, dark):
        w = land.city
        for q in land.autos:
            hang = 0.35 if q.kind in citycars.HOVER else 0.0
            self._one_car(q.kind, q.paint, self._city_put(w, q.x, q.z, hang, math.degrees(q.yaw)), dark,
                          law=q.law and q.crew > 0)
        for _, kind, paint, x, z, yaw in land.parked():
            y = 0.35 if kind in citycars.HOVER else 0.0
            y += cybercity.KERB if w.c.floor(x, 0.0, z) > 0.1 else 0.0
            self._one_car(kind, paint, self._city_put(w, x, z, y, math.degrees(yaw)), 0.0, False)
        self._air_cars(land, w, dark)
        for what, x, z, yaw, kind in land.leg_marks():
            y = w.c.floor(x, 0.0, z)
            if what == "car":
                self._one_car(kind, 2, self._city_put(w, x, z, y + 0.35 * (kind in citycars.HOVER),
                                                      math.degrees(yaw)), 0.0, False)
                y += 1.6
            else:
                m = self.store.afield("crate")
                if m is not None:
                    self.outs.append((m.things["body"], self._seen(self._city_put(w, x, z, y, 30.0))))
            q = self._seen(self._city_put(w, x, z, y + 1.3))[:3, 3]
            self.glow.dot(q, 0.4 + 0.12 * math.sin(self.time * 4), (0.9, 0.65, 0.2))

    def _car_mob(self, land, m, stand, eye, far):
        """One that's yours, or nobody's, standing about."""
        if far > 500:
            return
        k, up = m.look, unit(m.p)
        hang = 0.35 if k["mech"] in citycars.HOVER and m.mode != "down" else 0.0
        T = np.eye(4)
        d = unit(land.slope(up, 3.0)) if land.city is None else up
        z = unit(sub(m.way, mul(d, dot(m.way, d))))
        T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = cross(d, z), d, z, add(m.p, up, hang)
        self._one_car(k["mech"], k.get("paint", 0), T, 0.0, False)
        if m.mode == "down" and random.random() < 0.3:
            self.dirt.one(add(m.p, up, 1.0), add(mul(up, 2.0), [random.gauss(0, 0.5) for _ in range(3)]),
                          (0.14, 0.13, 0.12), 0.3, 1.8, 0.5)

    def _auto(self, game):
        """For Giantry._car: (Model, a matrix on the planet's axes, how hard it's going, how near the ground)."""
        land, q = game.land, game.land.mech
        m = self.store.best(("traffic", q["kind"], 0 if q["kind"] in citycars.LAW else q.get("paint", 0) % 8), 0.5, 1.0)
        if m is None or "body" not in m.things:
            return None
        up, s = land.up, mechs.spec(q["kind"], q["who"])
        off = size(land.p) - land.R - land.high(up)
        low = max(0.0, 1.0 - off / 4.0)
        d = up if land.city is not None or land.flying else unit(add(mul(up, 1.0 - low), land.slope(up, 3.0), low))
        z = unit(sub(land.hips, mul(d, dot(land.hips, d))))
        P = np.eye(4)
        P[:3, 0], P[:3, 1], P[:3, 2] = cross(d, z), d, z
        k = 26.0 if s.gift == "glide" else -5.0
        P = P @ place(pitch=-max(-14.0, min(18.0, dot(land.vel, up) * 0.9 * (s.gift == "glide"))),
                      roll=max(-24.0, min(24.0, k * getattr(land, "tilt", 0.0) * min(1.0, land.speed / 14) * 4)))
        P[:3, 3] = add(land.p, up, 0.35 + 0.02 * math.sin(self.time * 2.1) if s.gift == "glide" else 0.0)
        return m, P, min(1.0, land.speed / s.speed[1]), low

    def _your_auto(self, game, land):
        got = self._auto(game)
        if got is None:
            return
        m, P, power, low = got
        M = self._seen(P)
        burn = (1.0, 0.8, 0.6, 0.4) if self.quiet.get("mech", 0) > self.time else None
        self.outs.append((m.things["body"], M, {"burn": burn}) if burn else (m.things["body"], M))
        self.muzzles = {}
        up = np.asarray(land.up)
        dark = min(1.0, max(0.0, 0.25 - float(np.dot(up, self.on[0][:3, :3].T @ self.look.sun))) / 0.25)
        long, wide, high = m.made.size
        if dark > 0.05:
            for at, hue in m.made.lights:
                self.glow.dot((M @ np.array([*at, 1.0]))[:3], 0.14, mul(hue, 0.5 * dark))
            for e in (-1, 1):
                self.lamps.append(((M @ np.array([e * wide * 0.5, 0.9, long * 0.5 + 5.0, 1.0]))[:3],
                                   mul((1.0, 0.96, 0.86), 2.2 * dark), 26.0))
        if land.mech["health"] < 0.35 and random.random() < 0.4:
            self.dirt.one(add(land.p, up, high), add(mul(up, 2.0), [random.gauss(0, 0.5) for _ in range(3)]),
                          (0.15, 0.14, 0.13), 0.25, 1.4, 0.5)

    @staticmethod
    def auto_eye(made):
        """Where the camera is on it: over the bonnet, or in front of a tall one's nose."""
        long, wide, high = made.size
        return (0.0, high * 0.62, long * 0.5 + 0.05) if high > 2.0 else (0.0, high * 0.80, long * 0.27)

    # ------------------------------------------------------------------ indoors
    def _city_home(self, game, B):
        """For _inside: the furniture of a home of yours, and a dealer's cars."""
        p, i = game.house
        if not cybercity.is_one(p):
            return
        door = game.door
        if door.what == "cars":
            for j, (x, z, yaw) in enumerate(cityrooms.SHOWN):
                kind, *_ = game.shown_cars()[j % len(game.shown_cars())]
                m = self.store.best(("traffic", kind, (door.seed + j) % 8), 0.5, 1.0)
                if m is not None and "body" in m.things:
                    y = 0.35 if kind in citycars.HOVER else 0.0
                    self.outs.append((m.things["body"], B @ place((x, y, z), yaw=yaw)))
        home = game.home_here()
        if home is None:
            return
        hues, carried = list(homes.COLOURS.values()), game.placing
        for i, (kind, x, z, turn, hue) in enumerate(home["things"]):
            if carried and carried["i"] == i:
                continue
            m = self.store.get(("furniture", kind, hues[hue % len(hues)]), 2.0)
            if m is not None and "body" in m.things:
                moved = game.stuff.place(i)
                self.outs.append((m.things["body"], B @ (place((x, 0.0, z), yaw=turn) if moved is None else moved)))
        if carried:
            (x, z, turn), why = game.arc_aimed()
            m = self.store.get(("furniture", carried["kind"], hues[carried["colour"]]), 0.5)
            if m is not None and "body" in m.things:
                self.outs.append((m.things["body"], B @ place((x, 0.02, z), yaw=turn),
                                  {"paint": (1.6, 0.4, 0.3) if why else (0.6, 1.5, 0.8)}))

    def _city_keys(self, land, p):
        """What to have before you're let out there."""
        _, w, cells, M, quarters = self._city_lay(p, land.R)
        km2 = p.has["city"]["km2"]
        x, _, z = w.inn(land.p)
        keys, near = [("city roads", p.seed, km2, int(land.R))], sorted(cells, key=lambda c: math.dist(c.at, (x, z)))
        for c in near:
            far = math.dist(c.at, (x, z)) - 72
            keys.append(("city", c.kind, c.var, 1.0 if far < 60 and self.detail > 0.8 else 0.5 if far < 300 else 0.2))
        keys += [("city far", p.seed, km2, *q, int(land.R)) for q, some in quarters.items()
                 if min(math.dist(cells[i].at, (x, z)) for i in some) > 850]
        return keys[:70]


# --------------------------------------------------------------------------- the game
class Citizen:
    """What a Voyage has of it. level: which floor of a megabuilding you're on."""
    level = 0
    _rooms = None
    shop = "arms"
    _flash = 0.0

    # ------------------------------------------------------------------ in at a door
    @property
    def door(self):
        """The cybercity.Door you're behind, or None."""
        if not self.house or not cybercity.is_one(self.house[0]):
            return None
        return self._city_plan(self.house[0]).doors[self.house[1]]

    @staticmethod
    def _city_plan(p):
        return cybercity.plan(p.seed, p.has["city"]["km2"])

    def city_part(self, p):
        """(the cell, which of its parts) you're in, in a city; None if you aren't."""
        q = self.door
        return (q.cell, self._city_plan(p).building(q)[0]) if q is not None and self.house[0] is p else None

    def city_here(self):
        """The city you're in, in the street or behind one of its doors: its Place, or None."""
        if self.house:
            return self.house[0] if cybercity.is_one(self.house[0]) else None
        L = self.land
        return L.city.p if self.mode == "foot" and L is not None and L.city is not None else None

    def lodging(self):
        """The procibattle.lodgings.Lodging you're standing in, or None."""
        q = self.door
        return self.u.lodging(self.house[0], q, self.level) if q is not None and cityrooms.homely(q.what, self.level) \
            else None

    def home_here(self):
        """The homes home you're in, if it's yours; or None."""
        q = self.lodging()
        return q.home if q is not None else None

    def _rooms_key(self, p, door, level):
        q = self.u.lodging(p, door, level)
        home = q.home if q is not None else None
        seed = door.seed if door.what != "mega" else 0
        paint = (home["wall"], home["floor"]) if home is not None else None
        return "city rooms", door.what, p.looks, seed, level, paint

    def _city_model(self):
        """The Model of the rooms you're in; the last there was, while they're being painted."""
        p, i = self.house
        store = self.pic.store
        m = store.get(self._rooms_key(p, self.door, self.level), 0.0)
        now = self._rooms
        if m is None:
            return now[1] if now is not None and now[0] == (p.id, i, self.level) else None
        if now is None or now[1] is not m:
            m.bare = getattr(m, "bare", None) or list(m.interior.blocks)  # (without anybody's furniture)
            m.interior.blocks[:] = m.bare
            self._rooms = (p.id, i, self.level), m, m.bare, None
            if self.deck is not None and now is not None and now[0] == self._rooms[0]:
                self.deck.inn = m.interior
        self._furnished()
        return m

    def _furnished(self):
        """A home's furniture is in the way of feet, and some of it's to sit on."""
        key, m, bare, sign = self._rooms
        home = self.home_here()
        if home is None:
            return
        what = self.door.what
        homes.settle(home, cityrooms.home_rooms(what, self.level), cityrooms.home_clear(what, self.level))
        new = tuple(map(tuple, home["things"]))
        if new != sign:
            from andopy_gui.maker.cosmos_arc import seats_of
            self._rooms = key, m, bare, new
            m.interior.blocks[:] = bare + homes.blocks(home)
            if self.deck is not None:
                self.deck.spots = [s for s in self.deck.spots if s.room != "home"] + seats_of(home)

    def _behind_door(self, p, door, level=0):
        """What there must be to go in there."""
        c = self._city_plan(p).cells[door.cell]
        return self._rooms_key(p, door, level), ("city without", c.kind, c.var, self._city_plan(p).building(door)[0])

    def _foresee(self, t):
        """What's behind a door you're standing at is made before you ask."""
        if getattr(t, "kind", "") == "door" and "building" in t.more:
            p = self.u.places.get(t.more["town"])
            if not cybercity.is_one(p):                  # (a small town's houses are there already)
                return
            for k in self._behind_door(p, self._city_plan(p).doors[t.more["index"]]):
                self.pic.store.ask(k, 0.2)

    def _city_in(self, p, i, level=0, lift=False):
        """Through one of a city's doors, or out of a lift. False till the rooms are made."""
        door = self._city_plan(p).doors[i]
        key, cut = self._behind_door(p, door, level)
        m = self.pic.store.get(key, 0.0)
        if key not in self.pic.store.failed and (m is None or self.pic.store.get(cut, 0.1) is None):
            self.pic.store.step(0.05)
            return False
        if m is None:
            return None
        self.house, self.level, self.mode, self._rooms = (p, i), level, "deck", None
        inn = m.interior
        r = next(r for r in inn.rooms if r.name == ("lift" if lift or level else "out"))
        q = next(q for q in inn.doors if r.name in q["rooms"])  # (you look the way in, or out of the lift)
        mid = (q["at"], (q["lo"] + q["hi"]) / 2) if q["axis"] == "z" else ((q["lo"] + q["hi"]) / 2, q["at"])
        at = r.middle
        if not (lift or level):  # just inside
            n = unit((mid[0] - at[0], 0.0, mid[1] - at[1]))
            at = next((a for a in ((mid[0] + n[0] * k, mid[1] + n[2] * k) for k in (1.1, 1.6, 2.4, 0.4))
                       if inn.floor(*a, 0.35) is not None), mid)
            yaw = math.atan2(n[0], n[2])
        else:
            yaw = math.atan2(mid[0] - at[0], mid[1] - at[1])
        full = 1.6 if door.what in ("bar", "mega") else 0.0 if cityrooms.homely(door.what, level) else 0.9
        self.deck = O.Deck(inn, p.owner or "league", door.seed + 31 * level + int(self.u.time // 900), full, at=at,
                           yaw=yaw)
        self._city_model()
        self._somebody_known(p, i, level)
        self.near = self.seat = None
        self.sound("lever", 0.4)
        self.did("indoors")
        return True

    def _somebody_known(self, p, i, level):
        """Whoever's worth knowing here stands where you'll see them."""
        L, d = self.land, self.deck
        q = L.contact_at(self._city_plan(p).main_door(self.door).index) if L.city is not None else None
        if q is None or level:
            return
        f = next((f for f in d.folk if f.stays and f.clip in ("idle", "talk") and not f.what), None)
        if f is None:
            r = next((r for r in d.inn.rooms if r.name == "front"), d.inn.rooms[0])
            spots = [(r.x0 + u * (r.x1 - r.x0), r.z0 + v * (r.z1 - r.z0)) for u in (0.28, 0.72, 0.18, 0.82, 0.5)
                     for v in (0.7, 0.55, 0.4)]
            at = next((a for a in spots if d.inn.floor(*a, 0.5) is not None and
                       all(math.dist(a, f.at) > 1.2 for f in d.folk)), r.middle)
            f = O.Folk("", "crew", "human", 1, at, 0.0, "idle", d.inn.floor(*at) or 0.0)
            d.folk.append(f)
        f.name, f.role, f.people, f.seed, f.what, f.stays = q.name, q.role, q.people, q.seed, "tale", True
        f.key = q.key

    def _door_frame(self):
        """Where the rooms you're in stand, on the planet's axes: a 4x4 matrix."""
        p, q = self.house[0], self.door
        _, w, *_ = self.pic._city_lay(p, self.land.R)
        return self.pic._city_put(w, *q.at, cybercity.KERB + 0.03 + self._city_plan(p).high(q, self.level), q.yaw)

    def _city_out(self, roof=False):
        """Out into the street, or onto the roof."""
        p, q, L = self.house[0], self.door, self.land
        a, off = math.radians(q.yaw), 2.6
        L.go_to(L.city.way(q.at[0] + math.sin(a) * off, q.at[1] + math.cos(a) * off) if L.city is not None
                else self.pic._city_lay(p, L.R)[1].way(q.at[0] + math.sin(a) * off, q.at[1] + math.cos(a) * off))
        w = L.city
        L.ahead = L._flat(w.turn(a))
        if roof:
            L.p = w.out(*w.c.roof(w.c.cells[q.cell]))
            L.up = unit(L.p)
        self.level, self._rooms = 0, None
        L.pitch, self.mode, self.deck, self.house, self.near = 0.0, "foot", None, None, None
        self.placing = None
        self.sound("lever", 0.4, 0.9)

    def _to_use_city(self):
        """For _to_use_inside, behind a city's door: what's in reach there that Deck.near doesn't have."""
        d, q = self.deck, self.door
        if self.level == 0:
            r = next((r for r in d.inn.rooms if r.name == "out"), None)
            if r is not None and r.x0 - 1.2 < d.at[0] < r.x1 + 1.2 and r.z0 - 1.6 < d.at[1] < r.z1 + 1.6:
                return "out"
        return "home" if self.lodging() is not None and any(
            a <= d.at[0] <= c and b <= d.at[1] <= e
            for a, b, c, e in cityrooms.home_rooms(q.what, self.level)) else None

    def _city_words(self, t):
        """What's by you, for the prompt; None if it's none of this."""
        if self.door is None:
            return None
        if t == "home":
            q = self.lodging()
            return "see to your home" if q.home is not None else f"it's to let: {q.rent:,.0f} a day"
        what = getattr(t, "what", "")
        if what == "lift":
            return "take the lift"
        if what == "tale":
            return f"talk to {t.name}, {self.land.contact(t.key).trade.lower()}"
        if what == "police":
            return f"talk to {t.name} (the desk)"
        return None

    def _city_use(self, t):
        """Whether it was something behind a city's door, and has been seen to."""
        q = self.door
        if q is None or t is None or t == "out":
            return False
        if t == "home":
            self.open("Home")
            return True
        what = getattr(t, "what", "")
        if what == "lift":
            self.open("Floors")
            return True
        if not isinstance(t, O.Folk):
            return False
        self.talking = t
        if what == "tale":
            words, job = self.land.talk_to(t.key)
            self.said(t.name, words, 6.0 + len(words) * 0.05)
            self.offer = (t.name, words, job) if job is not None else None
            if job is not None:
                self.open("Offer")
            return True
        if not what:
            return False
        if what == "healing":
            fee = 0 if self.land.perk("doctor") else 60
            f = O.foot(self.u)
            if f["health"] >= cybernetics.most(self.u):
                self.said(t.name, "There's nothing the matter with you that I could charge for. Unless you'd like to "
                          "be better than well: that's under Body.")
            elif self.u.you.money >= fee:
                self.u.you.money -= fee
                f["health"] = cybernetics.most(self.u)
                self.note(f"Patched up{f', for {fee}' if fee else ''}")
                self.sound("heal", 0.4)
            self.giver = self.land.desk(q) if q.what in ("clinic", "mega") else None
            self.open("Jobs")
            return True
        self.said(t.name, O.chat(self.u, t.name, self.deck.faction))
        self.giver = self.land.desk(self._city_plan(self.house[0]).main_door(q))
        floor = cybercity.STOPS[self.level][2] if q.what == "mega" else ""
        group = SELLS.get(q.what) or {"arms": "arms", "goods": "food", "crafting": "parts" if floor == "works" else
                                      "gear"}.get(what if q.what == "mega" else "")
        if q.what == "cars" and what == "crafting":
            self.open("Cars")
        elif group and what in ("goods", "arms", "crafting"):
            self.shop = group
            self.open("Shop")
        else:
            self.open("Jobs")
        return True

    def ride_to(self, level):
        """By a megabuilding's lift."""
        p, i = self.house
        self.sound("lever", 0.4, 0.7)
        if cybercity.STOPS[level][2] == "roof":
            self._dim(lambda: self._city_out(True), "One moment")
        else:
            self._dim(lambda: self._city_in(p, i, level, True), "One moment")

    def shown_cars(self):
        some = [q for q in self.u.cars_for_sale() if traffic.KINDS[q[0]][0] < 5.7 and traffic.KINDS[q[0]][2] < 2]
        return [some[(self.door.seed * 3 + j * 2) % len(some)] for j in range(3)] if self.door else some

    def _map_key(self):
        if self.ctl.tap("m") and self.city_here() is not None:
            self.open("City")

    # ------------------------------------------------------------------ each frame, and what's happened
    def _city_live(self, dt):
        """While you're indoors the street outside goes on."""
        L = self.land
        self._flash = max(0.0, self._flash - dt)
        if self.house and L is not None and L.city is not None and self.door is not None:
            L._drive_autos(dt)
            st = L.city_state()
            if st["heat"] > 0:  # (they've lost sight of you)
                st["heat"] = max(0.0, st["heat"] - dt / 14.0)

    def _city_event(self, e):
        """For _foot_events: whether it was one of these."""
        L, u, pic, k = self.land, self.u, self.pic, e[0]
        if k == "city":
            c = L.city.c
            self.say(e[1].name, 4.0)
            self.note(f"{c.area:.1f} square kilometres of it. M: the map")
            self.sound("discovery", 0.5)
            self.did("city", len({p for p in u.you.more["foot"].get("cities", {})}))
        elif k == "heat":
            n = e[1]
            if n <= 0:
                self.note("The police have lost interest")
                self.sound("quest_complete", 0.25, 1.2)
            else:
                self.note("The police are after you" if n >= 2 else "The police would like a word with you", False)
                self.sound("alarm", 0.35, 1.3)
        elif k == "sirens":
            self.sound("alarm", 0.2, 1.8)
        elif k == "arrested":
            self.fade = 1.0
            self.view = "eyes" if self.view == "eyes" else self.view
            self.reading, self.state = ["The police station", f"They have you. {e[1]:,.0f} credits, and a talk about "
                                        "citizenship. You're put out at the front with your belt in a bag.",
                                        None], "read"
            self.sound("lever", 0.5, 0.6)
        elif k == "woke":
            self.fade = 1.0
            self.building = None
            words = {"clinic": "A hospital. Somebody has sewn you up, neatly, and gone home.",
                     "police": "The police station. You were shot, mended and fined, in that order."}[e[1]]
            self.reading, self.state = ["You wake", words + (f" It came to {e[2]:,.0f} credits." if e[2] else
                                                             " There's no bill."), None], "read"
        elif k == "crash":
            self.shake = max(self.shake, min(1.5, e[2] * 0.08))
            self.sound("explosion" if e[2] > 16 else "blunt_hit", 0.4, 1.3, at=self.ashore(e[1]))
            rumble.pulse(0.2, min(1.0, e[2] * 0.05))
            pic.dirt.burst(e[1], 14, 7.0, (1.0, 0.75, 0.4), 0.06, 0.5)
        elif k == "honk":
            self.sound("steam_whistle", 0.12, 0.7, at=self.ashore(e[1]))
        elif k == "corner":
            self.note(f"That corner's quiet now. The {e[1]} will remember")
            self.sound("quest_complete", 0.3)
            self.did("corner")
        elif k == "stolen" and e[2] == "city":
            self.note(f"You're in somebody's {citycars.CARS[e[1]['kind']][0].lower()}", False)
            self.sound("engine_jet", 0.25, 1.5)
            self.did("joyride")
        elif k == "leg":
            self.say(e[2], 3.0)
            self.sound("ui_confirm", 0.3, 1.1)
        elif k == "words":
            self.said(e[1], e[2], 6.0 + len(e[2]) * 0.05)
        elif k == "friend":
            self.note(e[2])
            self.sound("level_up", 0.35)
            self.did("friend")
        elif k == "failed":
            self.note(f"{e[1]['title']}: {e[2].lower()}", False)
            self.sound("unit_lost", 0.3)
        else:
            return False
        return True

    # ------------------------------------------------------------------ on the glass
    def _route(self):
        """((x, z) you're bound for in the city, words) or None: what you've marked, or a job's next step."""
        L = self.land
        w = L.city
        st = L.city_state()
        if st["goal"]:
            if math.dist(st["goal"], w.xz(L.up)) < 14:
                st["goal"] = None
            else:
                return tuple(st["goal"]), "Your mark"
        for j in L.city_jobs():
            words, at, _ = L.job_leg(j)
            if at is not None:
                return at, words
        return None

    def _hud_city(self, dl, f, k):
        """For _hud_foot: the street map in the corner, what's next in a job, and how badly you're wanted."""
        L = self.land
        w = L.city
        if w is None or L.cave is not None:
            return
        x, y, z = w.inn(L.p)
        if math.hypot(x, z) > w.c.reach + 150:
            return
        r = (62 if self.ctl.touch else 80) * k
        (end, down), n = self.over(k), len(self.mates.friends) if self.mates is not None else 0
        if self.helm.stage is not None:                  # (in a headset: right under how one's friends are)
            down += (10 + 21 * n - 48) * k
        cx, cy = end + 2 * k - r, down + r + (92 if self.ctl.touch else 48) * k
        go = self._route()
        self._street_map(dl, (cx, cy), r, 230.0, k, go)
        yy = cy + r + 15 * k
        c = w.c.cell_at(x, z)
        text = f"{cybercity.KINDS[c.kind][0]}, {cybercity.DISTRICTS[c.district]}" if c is not None else w.p.name
        hud.text(dl, (cx, yy), DIM, text, 12 * k, centre=True)
        heat = L.heat
        if heat > 0:
            for i in range(5):
                on = heat > i
                blink = on and heat - i < 1 and self.t % 0.6 < 0.3
                a = cx - 32 * k + i * 16 * k, yy + 18 * k
                dl.add_circle_filled(a, 5.5 * k, hud.col(RED if on and not blink else (60, 60, 70), 0.95), 5)
        y = 118 * k
        for j in L.city_jobs()[:3]:
            words, at, left = L.job_leg(j)
            far = f"  {math.dist(at, (x, z)):.0f} m" if at is not None else ""
            text = f"{words}{far}" + (f"   {int(left) // 60}:{int(left) % 60:02}" if left is not None else "")
            hud.text(dl, (f.width / 2, y), RED if left is not None and left < 20 else GOLD, text, 15 * k, centre=True)
            y += 20 * k

    def _street_map(self, dl, at, r, wide, k, go=None):
        """The streets round you, the way you look upwards. wide: how many metres to its edge."""
        L = self.land
        w = L.city
        x, _, z = w.inn(L.p)
        yaw = w.yaw(L.aim() if L.mech is None else L.hips)
        s, c = math.sin(yaw), math.cos(yaw)
        q = r / wide

        def on(a, b):
            a, b = a - x, b - z
            return at[0] - (a * c - b * s) * q, at[1] - (a * s + b * c) * q

        dl.push_clip_rect((at[0] - r, at[1] - r), (at[0] + r, at[1] + r), True)
        dl.add_rect_filled((at[0] - r, at[1] - r), (at[0] + r, at[1] + r), hud.col((22, 28, 38), 0.72), 6 * k)
        half = cybercity.CELL / 2 - cybercity.ROAD
        for i in w.c.near(x, z, wide * 1.5):
            p = [on(i.at[0] + a * half, i.at[1] + b * half) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            dl.add_quad_filled(*p, hud.col(HUES[i.kind], 0.8))
        if go is not None:
            way = w.c.way((x, z), go[0]) + [go[0]]
            for a, b in zip([(x, z)] + way, way):
                dl.add_line(on(*a), on(*b), hud.col(GOLD, 0.9), 2.5 * k)
            p = on(*go[0])
            p = max(at[0] - r + 5 * k, min(at[0] + r - 5 * k, p[0])), max(at[1] - r + 5 * k,
                                                                         min(at[1] + r - 5 * k, p[1]))
            dl.add_circle_filled(p, 4.5 * k, hud.col(GOLD))
        for m in L.mobs.values():
            if m.kind in ("ganger", "police") and m.mode != "down" and (m.kind == "ganger" or L.heat > 0):
                dl.add_circle_filled(on(*w.xz(unit(m.p))), 2.6 * k, hud.col(RED if m.kind == "ganger" else BLUE))
        for a in L.autos:
            if a.crew:
                dl.add_circle_filled(on(a.x, a.z), 3.4 * k, hud.col(BLUE if self.t % 0.4 < 0.2 else RED))
        dl.pop_clip_rect()
        dl.add_triangle_filled((at[0], at[1] - 6 * k), (at[0] - 4 * k, at[1] + 5 * k), (at[0] + 4 * k, at[1] + 5 * k),
                               hud.col(WHITE))
        dl.add_rect((at[0] - r, at[1] - r), (at[0] + r, at[1] + r), hud.col((90, 120, 140), 0.8), 6 * k)

    # ------------------------------------------------------------------ the pages
    def _city_pages(self):
        out, u = [], self.u
        p, q = self.city_here(), self.door
        if getattr(self, "offer", None):
            out.append(("Offer", self.page_offer))
        if p is not None:
            out.append(("City", self.page_city))
        if q is not None and q.what == "mega":
            out.append(("Floors", self.page_floors))
        if self.lodging() is not None:
            out.append(("Home", self.page_flat))
        at = p or u.places.get(u.you.place)
        if at is not None and (u.sells(at) if not cybercity.is_one(at) else q is not None and (
                q.what in SELLS or q.what == "mega")):
            out.append(("Shop", self.page_shop))
        if q is not None and q.what == "cars" or u.cars:
            out.append(("Cars", self.page_cars))
        if u.parcels:
            out.append(("Deliveries", self.page_parcels))
        return out

    def page_offer(self, f):
        """What somebody wants of you."""
        who, words, j = self.offer
        self._big(j["title"])
        imgui.text_wrapped(words)
        imgui.spacing()
        for leg in j["legs"]:
            imgui.bullet_text(leg["say"] + (f": {leg['by']}" if leg.get("by") else ""))
        imgui.text_colored((0.6, 0.95, 0.7, 1.0), f"{j['pay']:,.0f} credits")
        if imgui.button("I'll do it"):
            why = self.land.accept(j)
            self.note(why or f"Taken on: {j['title']}", not why)
            self.sound("ui_error" if why else "ui_confirm", 0.35)
            self.offer = None
            self.shut()
        imgui.same_line()
        if imgui.button("Not now"):
            self.offer = None
            self.shut()

    @staticmethod
    def _big(text):
        from andopy_gui.maker.cosmos_menu import big
        big(text)

    def page_city(self, f):
        """The map: press on it to mark somewhere."""
        from andopy_gui.maker.cosmos_menu import credits, off
        p, L = self.city_here(), self.land
        w = L.city
        if w is None:
            return
        c, st, k = w.c, L.city_state(), max(1.0, imgui.get_font_size() / 13.0)
        wide, deep = imgui.get_content_region_avail()
        side = min(wide * 0.60, deep - 6, 640 * k) if wide > 560 * k else wide
        x0, y0 = imgui.get_cursor_screen_pos()
        imgui.invisible_button("map", (side, side))
        half = c.reach * 0.80 + 40
        q = side / 2 / half
        dl = imgui.get_window_draw_list()
        dl.push_clip_rect((x0, y0), (x0 + side, y0 + side), True)
        dl.add_rect_filled((x0, y0), (x0 + side, y0 + side), hud.col((22, 28, 38)))

        def on(x, z):
            return x0 + side / 2 + x * q, y0 + side / 2 + z * q

        r = cybercity.CELL / 2 - cybercity.ROAD
        for i in c.cells.values():
            dl.add_rect_filled(on(i.at[0] - r, i.at[1] - r), on(i.at[0] + r, i.at[1] + r), hud.col(HUES[i.kind]))
            if i.gang >= 0:
                dl.add_rect(on(i.at[0] - r, i.at[1] - r), on(i.at[0] + r, i.at[1] + r),
                            hud.col(((255, 120, 90), (255, 200, 80), (190, 120, 255))[i.gang], 0.55))
        find = getattr(self, "finding", "")
        for d in c.doors:
            if d.what == find:
                dl.add_circle_filled(on(*d.at), 3.6 * k, hud.col(GOLD))
        for o in L.contacts():
            if o.known:
                dl.add_circle_filled(on(*o.door.at), 4.2 * k, hud.col(GREEN if o.ready else DIM))
        for j in L.city_jobs():
            at = L.job_leg(j)[1]
            if at is not None:
                dl.add_circle(on(*at), 6 * k, hud.col((255, 180, 90)), 0, 2.0 * k)
        for h in self.u.lodgings():
            if h.place is p:
                dl.add_rect(tuple(v - 5 * k for v in on(*h.door.at)), tuple(v + 5 * k for v in on(*h.door.at)),
                            hud.col(GREEN), 0, 2.0 * k)
        for m in self.u.cars:
            if m["at"][:2] == [L.system, L.body]:
                a, b = on(*w.xz(tuple(m["at"][2:])))
                dl.add_rect_filled((a - 3 * k, b - 3 * k), (a + 3 * k, b + 3 * k), hud.col(BLUE))
        if st["goal"]:
            dl.add_circle(on(*st["goal"]), 7 * k, hud.col(GOLD), 0, 2.5 * k)
        a, b = on(*w.xz(L.up))
        dl.add_circle_filled((a, b), 4.5 * k, hud.col(WHITE))
        dl.pop_clip_rect()
        if imgui.is_item_hovered():
            mx, my = imgui.get_mouse_pos()
            at = (mx - x0 - side / 2) / q, (my - y0 - side / 2) / q
            i = c.cell_at(*at)
            if i is not None:
                imgui.set_tooltip(f"{cybercity.KINDS[i.kind][0]}, {cybercity.DISTRICTS[i.district]}" +
                                  (f"\nThe {c.gangs[i.gang]}'s" if i.gang >= 0 else "") +
                                  "".join(f"\n{d.name}" for d in c.by_cell[i.key][:5]))
                if imgui.is_item_clicked():
                    st["goal"] = [float(v) for v in at]
                    self.sound("ui_click", 0.3)
        if wide > 560 * k:
            imgui.same_line()
        imgui.begin_child("beside", (0, side if wide > 560 * k else 260 * k))
        self._big(f"{p.name}, {c.area:.1f} km²")
        heat = L.heat
        if heat > 0:
            imgui.text_colored((1.0, 0.6, 0.45, 1.0), "The police want you" if heat >= 2 else
                               "The police would like a word")
            off(self.u.you.money >= L.fine())
            if imgui.button(f"Pay the fine: {credits(L.fine())}"):
                L.pay_fine()
                self.sound("coin", 0.4)
            imgui.end_disabled()
        imgui.set_next_item_width(-1)
        names = list(SIGNS)
        got, n = imgui.combo("##find", names.index(find) + 1 if find in names else 0,
                              ["Find..."] + list(SIGNS.values()))
        if got:
            self.finding = names[n - 1] if n else ""
            if n:
                here = w.xz(L.up)
                d = min((d for d in c.doors if d.what == self.finding),
                        key=lambda d: math.dist(d.at, here), default=None)
                if d is not None:
                    a = math.radians(d.yaw)
                    st["goal"] = [d.at[0] + math.sin(a) * 3.0, d.at[1] + math.cos(a) * 3.0]
                    self.note(f"Marked: {d.name}, the nearest")
        if st["goal"]:
            if imgui.button("Forget the mark"):
                st["goal"] = None
        self._big("People")
        for o in L.contacts():
            if not o.known:
                continue
            n = len(citytales.TALES[o.key].chapters)
            imgui.push_id(o.key)
            if imgui.small_button("Mark"):
                a = math.radians(o.door.yaw)
                st["goal"] = [o.door.at[0] + math.sin(a) * 3.0, o.door.at[1] + math.cos(a) * 3.0]
            imgui.same_line()
            imgui.text(f"{o.name}, {o.trade.lower()}")
            imgui.text_disabled(f"  {o.door.name}. " + ("A friend" if o.step >= n else "Waiting on you" if o.busy else
                                                        f"{o.step} of {n}, and wants to see you"))
            imgui.pop_id()
        for key in st["perks"]:
            t = next(t for t in citytales.TALES.values() if t.perk[0] == key)
            imgui.text_colored((0.6, 0.95, 0.7, 1.0), t.perk[1])
        self._big("Gangs")
        for i, name in enumerate(c.gangs):
            v = st["rep"][i]
            imgui.text(f"The {name}: " + ("friends" if f"truce {i}" in st["perks"] else
                       "at war with you" if v < -0.3 else
                                          "keep your distance" if v < 0.1 else "they'll let you by"))
        imgui.end_child()

    def homes_line(self):
        """For the assets page: the homes you have in cities."""
        for q in self.u.lodgings():
            hours = max(0.0, q.due - self.u.time) / ds.HOUR
            left = "yours" if q.owned else f"{q.rent:,.0f} a day, the next in {hours:.0f} hours"
            imgui.text(f"{q.name}, {q.place.name}")
            at = self.u.systems[q.place.system].name
            imgui.text_disabled(f"  {at}: {left}. {len(q.home['things'])} things in it")
            if self.u.you.place != q.place.id and self.mode in ("fly", "aboard"):
                imgui.same_line()
                if imgui.small_button(f"Set a course###{q.key}"):
                    self.set_course(("place", q.place.id))

    def page_floors(self, f):
        p, q = self.house[0], self.door
        plan = self._city_plan(p)
        for i, (name, _, kind) in reversed(list(enumerate(cybercity.STOPS))):
            words = name
            if kind == "homes":
                h = self.u.lodging(p, q, i)
                words += "  (yours)" if h.home is not None else f"  (to let: {h.rent:,.0f} a day)"
            imgui.begin_disabled(i == self.level)
            up = plan.building(q)[1].h if kind == "roof" else plan.high(q, i)
            if imgui.button(f"{words}   {up:.0f} m###{i}", (-1, 26)):
                self.shut()
                self.ride_to(i)
            imgui.end_disabled()

    def page_flat(self, f):
        """A home that's yours, or could be."""
        from andopy_gui.maker.cosmos_menu import credits, off
        q, u = self.lodging(), self.u
        self._big(q.name)

        def do(why):
            if why:
                self.note(why, False)
                self.sound("ui_error", 0.3)
            else:
                self.sound("coin", 0.4)
                self.note("It's yours. Your things will be where you left them")
                self.did("lodging")
                self._city_model()

        if q.home is None:
            imgui.text_wrapped("Empty, for now. You could sleep here, keep what you like about you, and paint it.")
        elif not q.owned:
            days = max(0.0, (q.due - u.time) / ds.DAY)
            imgui.text(f"Rented: {credits(q.rent)} a day, the next in {days * 24:.0f} hours")
            imgui.text_disabled(f"After {DAYS_GRACE:.0f} days unpaid, it goes to somebody else.")
        else:
            imgui.text("Yours, and paid for.")
        if q.home is None:
            off(u.you.money >= q.rent)
            if imgui.button(f"Rent it: {credits(q.rent)} a day"):
                do(u.rent_home(q))
            imgui.end_disabled()
            imgui.same_line()
        if not q.owned:
            off(u.you.money >= q.price)
            if imgui.button(f"Buy it: {credits(q.price)}"):
                do(u.buy_home(q))
            imgui.end_disabled()
        if q.home is None:
            return
        if not q.owned:
            imgui.same_line()
        if imgui.button("Sleep"):
            self.shut()
            self._dim(self._sleep_ship, "Sleep")
        self._home_things(q.home)
        imgui.spacing()
        if imgui.collapsing_header("Give it up"):
            got = homes.worth(q.home) * homes.BACK + (q.price * 0.75 if q.owned else 0.0)
            if imgui.button(f"Hand back the key: {credits(got)} to you, for all that's in it"):
                u.leave_home(q)
                self._rooms = None
                self.placing = None
                self.sound("coin", 0.4)

    def page_shop(self, f):
        from andopy_gui.maker.cosmos_menu import credits, off
        u = self.u
        p, q = self.city_here() or u.places.get(u.you.place), self.door
        groups = [SELLS[q.what]] if q is not None and q.what in SELLS else list(WARES)
        if len(groups) == 1:
            self.shop = groups[0]
        else:
            for i, g in enumerate(groups):
                if i:
                    imgui.same_line()
                if imgui.radio_button(WARES[g], self.shop == g):
                    self.shop = g
        c, k, L = u.ship, 1.0, self.land
        if q is not None:
            k = (0.8 if self.shop == "arms" and L.perk("arms") else 0.5 if self.shop == "food" and
                 L.perk("garden") else 1.0)
            port = u.nearest_harbour(p)
            quick = L.perk("couriers")
            imgui.text_wrapped(f"Large things are sent on to {port.name}, and are there in {3 if quick else 12} hours."
                               if port is not None else "There's no harbour in this system to send large things to.")
        else:
            imgui.text_disabled("What you buy here is on the quay already: it's fitted, or handed to you, at once.")
        if imgui.begin_table("shelves", 4, imgui.TableFlags_.row_bg | imgui.TableFlags_.borders_inner_v):
            for n in ("Name", "", "Price", "##buy"):
                imgui.table_setup_column(n, imgui.TableColumnFlags_.width_stretch, 2.0 if n in ("", "Name") else 1.0)
            for i, (what, name, price, large, about) in enumerate(u.shelves(self.shop, p, c)):
                price *= k
                imgui.table_next_row()
                imgui.push_id(i)
                imgui.table_next_column()
                imgui.text(name + ("  (sent on)" if large and q is not None else ""))
                imgui.table_next_column()
                imgui.text_wrapped(about)
                imgui.table_next_column()
                imgui.text(credits(price))
                imgui.table_next_column()
                off(price <= u.you.money)
                if imgui.small_button("Buy"):
                    n = len(u.parcels)
                    why = u.purchase(what, p, c, self.shop, price,
                                     0.25 if q is not None and L.perk("couriers") else 1.0)
                    kept = q is None and len(u.parcels) > n
                    self.note(why or (f"{name}: on its way to {u.nearest_harbour(p).name}" if large and q is not None
                                      else f"{name}: kept here till a ship of yours has room for it" if kept
                                      else f"{name}: yours"), not why)
                    self.sound("ui_error" if why else "coin", 0.35)
                    if not why and large and q is not None:
                        self.did("shop")
                imgui.end_disabled()
                imgui.pop_id()
            imgui.end_table()

    def page_parcels(self, f):
        """What's been sent on, and where it's got to."""
        u = self.u
        here = u.places.get(u.you.place)
        for i, q in enumerate(list(u.parcels)):
            at = u.places.get(q["at"])
            left = q["due"] - u.time
            imgui.push_id(i)
            imgui.text(q["name"])
            imgui.text_disabled(f"  {at.name}, {u.systems[at.system].name}: " + (
                f"there in {max(1, math.ceil(left / ds.HOUR))} hours" if left > 0 else "waiting for you"))
            if left <= 0 and here is at:
                if imgui.small_button(f"Have it, for the {u.ship.name}"):
                    why = u.collect(q)
                    self.note(why or f"{q['name']}: aboard", not why)
                    self.sound("ui_error" if why else "ui_confirm", 0.35)
            elif at.system == u.you.system and self.mode in ("fly", "aboard") and imgui.small_button("Set a course"):
                self.set_course(("place", at.id))
            imgui.pop_id()

    def page_cars(self, f):
        from andopy_gui.maker.cosmos_menu import credits, off
        u, L, q = self.u, self.land, self.door
        city = self.city_here() is not None
        sells = q is not None and q.what == "cars"
        if u.cars:
            self._big("Yours")
        for m in list(u.cars):
            imgui.push_id(m["id"])
            name = citycars.CARS[m["kind"]][0]
            on = city and m["at"][:2] == [L.system, L.body]
            imgui.text(f"{name}{', not strictly yours' if m['stolen'] else ''}: {m['health'] * 100:.0f}%")
            if city and self.mode == "foot" and L.mech is not m and not m["ship"] and imgui.small_button(
                    "Have it brought round"):
                if L.call_car(m):
                    self.note(f"The {name.lower()} is at the kerb")
                    self.sound("engine_jet", 0.2, 1.4)
                    self.shut()
            if sells and on:
                share = 0.7 if m["stolen"] and L.perk("fence") else None
                imgui.same_line()
                got = u.car_worth(m, share)
                if imgui.small_button(f"Sell it: {credits(got)}"):
                    u.sell_car(m, share)
                    self.sound("coin", 0.4)
            imgui.pop_id()
        if not sells:
            return
        self._big("For sale")
        n = traffic.PAINTS
        for i, hue in enumerate(n):
            if i:
                imgui.same_line()
            if imgui.color_button(f"paint {i}", (*(min(1.0, v * 1.4) for v in hue), 1.0),
                                  0, (26, 22) if getattr(self, "paint", 0) != i else (40, 22)):
                self.paint = i
        for kind, _, price, _ in u.cars_for_sale():
            name, health, speeds, *_ = citycars.CARS[kind]
            imgui.push_id(kind)
            off(price <= u.you.money)
            if imgui.button(f"{name}: {credits(price)}"):
                d, way = L.by_road(*q.at)
                m = u.buy_car(kind, getattr(self, "paint", 0), [L.system, L.body, *d])
                if isinstance(m, str):
                    self.note(m, False)
                else:
                    m["way"] = list(way)
                    L._mechs_about()
                    self.note(f"The {name.lower()} is outside, at the kerb")
                    self.sound("coin", 0.4)
                    self.did("car")
            imgui.end_disabled()
            imgui.same_line()
            imgui.text_disabled(f"{speeds[1] * 3.6:.0f} km/h, " + ("flies" if kind in citycars.HOVER else "on wheels"))
            imgui.pop_id()


__all__ = ["CARLIKE", "Citizen", "Skyline"]
