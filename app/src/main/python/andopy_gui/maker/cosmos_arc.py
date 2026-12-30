"""Genome Corp's station in a space game: its page, where modules are put together; its turbolifts; the apartment, which
you furnish as you like; and how it's drawn, module by module, with the ships in its docks and in its yard.

Arcology is a part of cosmos_view.Picture, Warden of cosmos_game.Voyage. The rules are procibattle.arcology (the
station) and procibattle.homes (the furniture), the looks procibattle.hifi.arcology and procibattle.hifi.furnish.
"""
import math
import random

import numpy as np

from andopy_gui import hud, imgui
from procibattle import arcology as A
from procibattle import deepspace as ds
from procibattle import homes
from procibattle.hifi import arcology as looks
from procibattle.hifi import cityrooms
from procibattle.hifi.geo import place, pointing
from procibattle.hifi.rooms import Spot
from procibattle.universe import FACTIONS, GOODS

GOLD, RED, FINE = (1.0, 0.8, 0.4, 1.0), (1.0, 0.7, 0.4, 1.0), (0.6, 0.8, 0.65, 1.0)
LUMPS = 25  # tonnes put in at a time
MACHINES = ("turret", "factory", "yard", "skunkworks", "drive", "solar", "water", "shield")
SHORT = {"walkway": "", "concourse": "Hall", "turbolift": "Lift", "mall": "Mall", "hab": "Hab", "garden": "Gdn",
         "lounge": "Bar", "clinic": "Med", "gallery": "View", "stores": "Str", "barracks": "Brk", "solar": "Solar",
         "water": "Water", "turret": "Gun", "shield": "Shld", "factory": "Factory", "skunkworks": "Skunkworks",
         "yard": "Shipyard", "drive": "Drive", "gate": "Gate"}
HUES = {"solar": (70, 110, 190), "water": (70, 150, 190), "turret": (190, 80, 70), "shield": (120, 110, 220),
        "factory": (180, 130, 60), "skunkworks": (150, 90, 160), "yard": (170, 150, 80), "drive": (210, 80, 140),
        "gate": (230, 140, 60),
        "garden": (80, 150, 80), "turbolift": (220, 110, 140), "barracks": (140, 90, 80)}


def ours(p):
    return p is not None and p.kind == A.KIND


def deck_rows(p, level):
    """What of a station's modules a deck of it is made after, always in the same order."""
    return tuple(sorted((m.kind, m.x, m.y, m.z, m.turn, 0, 0.0, False) for m in A.modules_of(p)
                        if m.done and m.y == level))


def deck_key(p, level):
    home = (p.has.get("home") or {}) if level == 0 else {}
    return "arc deck", p.seed % 3, level, deck_rows(p, level), (home.get("wall", 0), home.get("floor", 0))


def joint_rows(p):
    return tuple((m.kind, m.x, m.y, m.z, m.turn, 0, 0.0, False) for m in A.modules_of(p) if m.done)


def keys_of(p, level=0):
    """What to have before you're let out there."""
    some = [m for m in A.modules_of(p) if m.done]
    near = [m for m in some if max(abs(m.x), abs(m.z)) < 5]
    return [deck_key(p, level)] + [("arc", m.kind, m.look, 0.2) for m in near] + \
        [("arc joint", what, long) for what, long, _ in looks.joints(joint_rows(p))][:12]


class Floor:
    """One deck, as cosmos_game's _station_model gives a station's rooms: .made.frame, .interior, .things."""

    def __init__(self, model, level):
        self.model, self.level = model, level
        self.frame, self.made = looks.deck_frame(level), self
        self.interior, self.things = model.interior, model.things
        self.base, self.signed = list(self.interior.blocks), None

    def furnish(self, home):
        """Its furniture's in the way of feet. Whether that's news."""
        sign = tuple(map(tuple, home["things"])) if home else ()
        if sign == self.signed:
            return False
        self.signed = sign
        self.interior.blocks[:] = self.base + (homes.blocks(home) if home else [])
        return True


def seats_of(home):
    """Where one can sit, lie down or look something up, as an outland.Deck's spots."""
    out = []
    for what, at, turn, kind in homes.seats(home):
        a = math.radians(turn)
        far = homes.CATALOGUE[kind][3] / 2 + 0.45 if what == "use" else 0.0
        q = at[0] + math.sin(a) * far, at[1] + math.cos(a) * far
        out.append(Spot({"sit": "sit", "lie": "bed", "use": "console"}[what], q, turn + 180 * (what == "use"),
                        "charts" if what == "use" else "", "home"))
    return out


# --------------------------------------------------------------------------- how it's drawn
class Arcology:
    """What a Picture has of it."""
    _joints = None

    def _arc_parts(self, sc, p, game, M, far):
        """The modules, and what joins them."""
        rows, n = joint_rows(p), len(self.outs)
        if self._joints is None or self._joints[0] != (p.id, rows):
            self._joints = (p.id, rows), looks.joints(rows)
        for m in A.modules_of(p):
            T = M @ looks.place_of(m)
            q = float(np.linalg.norm(T[:3, 3]))
            wide = A.CELL * max(A.MODULES[m.kind]["long"], A.MODULES[m.kind]["wide"])
            if not m.done:
                self._arc_scaffold(m, T, q, wide)
                continue
            if self.much(wide, q) < 0.003:
                continue
            s = self.store.best(("arc", m.kind, m.look if m.kind == "factory" else 0), self.much(wide, q), 4.0)
            if s is None or "body" not in s.things:
                continue
            self.outs.append((s.things["body"], T, {"macro": s.made.macro}))
            if "turret" in s.things and q < 12000:
                for at, up, z in s.made.turrets:
                    self.outs.append((s.things["turret"], T @ self._arc_aim(sc, T, at, up) @ np.diag([z, z, z, 1.0])))
            if q < 9000:
                for at, colour, blink in s.made.lights[:16]:
                    if not blink or (self.time * 0.8 + at[0] * 0.01) % 1.0 < 0.14:
                        self.glow.dot((T @ np.array([*at, 1.0]))[:3], 2.4, [v * 0.6 for v in colour])
            if m.kind == "yard" and p.slips and p.slips[0][0] == "build":
                self._arc_slip(p.slips[0], T, q)
            if m.kind == "drive" and p.has.get("leap"):
                self._arc_winds(T, p.has["leap"][1])
        if far < 20000:
            for what, long, N in self._joints[1]:
                T = M @ N
                if self.much(8.0, float(np.linalg.norm(T[:3, 3]))) < 0.004:
                    continue
                s = self.store.get(("arc joint", what, long), 4.1)
                if s is not None and "body" in s.things:
                    self.outs.append((s.things["body"], T))
        if p.owner == "you":
            for _, at, c in sc.u.docks(p):
                if c is not None:
                    T = M @ place(at)
                    self.ship_at(c.kind, c.style, c.paint, T, float(np.linalg.norm(T[:3, 3])), glow=False)
        return len(self.outs) - n

    def _arc_aim(self, sc, T, at, up):
        """A gun turns to whatever's being shot at."""
        t = sc.movers.get(sc.target) if isinstance(sc.target, int) else None
        if t is None:
            return pointing(at, up, (0, 0, 1))
        v = np.array(sc.rel(t.ship.at)) - self.E - (T @ np.array([*at, 1.0]))[:3]
        v = T[:3, :3].T @ v
        return pointing(at, up, tuple(v / max(1e-6, float(np.linalg.norm(v)))))

    def _welders(self, T, size_, n=4):
        for i in range(n):
            a = (int(self.time * 0.8 + i * 0.37) * 7 + i * 13) % 97
            v = [math.sin(a * 1.7) * size_[0], math.cos(a * 2.3) * size_[1], math.sin(a * 0.9) * size_[2], 1.0]
            w = (T @ np.array(v))[:3]
            if random.random() < 0.6:
                self.glow.dot(w, 3.0, [v * random.uniform(0.4, 1.4) for v in (0.7, 0.85, 1.3)])
            if random.random() < 0.08:
                self.sparks.burst(tuple(w + self.E), 5, 22.0, (1.0, 0.75, 0.4), 0.6, 0.9)

    def _arc_scaffold(self, m, T, far, wide):
        k = 1.0 - m.left / A.MODULES[m.kind]["time"]
        s = None
        for stage in range(min(4, int(k * 5)), -1, -1):  # (till the next is made, the last)
            key = "arc site", m.kind, m.look, stage
            s = self.store.models.get(key)
            if s is not None and "body" in s.things:
                s.used = self.store.now
                break
            self.store.ask(key, 3.6)
            s = None
        if s is not None:
            self.outs.append((s.things["body"], T, {"macro": 6.0}))
        if far < 15000:
            c = A.MODULES[m.kind]
            self._welders(T @ place((0, 0, -A.CELL * (c["long"] - 1) / 2)),
                          (16.0 * c["wide"], 14.0 * (1 + c["up"]), 17.0 * c["long"]))

    def _arc_slip(self, slip, T, far):
        """The ship that's being built."""
        _, kind, style, left, whole, _ = slip
        (x, y, z), room, _ = looks.YARD
        long = ds.spec_of(kind)["long"]
        k = min(1.0, room / long)
        stage = min(4, int((1.0 - left / max(whole, 1e-6)) * 5))
        s = self.store.get(("arc hull", kind, style, stage), 3.8)
        N = T @ place((x, y, z), size=k)
        if s is not None and "body" in s.things:
            self.outs.append((s.things["body"], N, {"macro": long / 40.0}))
        if far < 15000:
            self._welders(T @ place((x, y, z)), (long * k * 0.10, long * k * 0.06, long * k * 0.45))

    def _arc_winds(self, T, left):
        """The drive, about to go."""
        k = max(0.0, 1.0 - left / A.SPOOL)
        mid = (T @ np.array([0.0, -12.0, -90.0, 1.0]))[:3]
        for i in range(int(20 + 60 * k)):
            a, b = i * 2.39996 + self.time * (1 + 4 * k), i * 0.7 + self.time
            r = 70.0 * (1.0 - (self.time * 0.6 + i * 0.137) % 1.0)
            v = np.array([math.cos(a) * r, math.sin(b) * r * 0.7, math.sin(a) * r])
            self.glow.dot(mid + v, 3.0 + 6.0 * k, (0.9 * k + 0.1, 0.25 + 0.2 * k, 0.8 * k + 0.2))
        self.glow.dot(mid, 30.0 + 160.0 * k * k, (0.5 * k, 0.25 * k, 0.6 * k))

    def _arc_home(self, game, B, eye):
        """For _inside: the furniture, and what you're about to put down."""
        home, rooms, _ = game._home_at()
        if home is None or game.home_here() is not None:  # (a city's are _city_home's)
            return
        hues = list(homes.COLOURS.values())
        x, _, z = eye
        x0, z0 = rooms[0][:2]
        if math.hypot(x - x0 - 12, z - z0 - 9) > 60:
            return
        carried = game.placing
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


# --------------------------------------------------------------------------- on foot, and the pages
class Warden:
    """What a Voyage has of it. arc_level: the deck you're on; placing: the furniture in your hands, or None."""
    arc_level, placing, arc = 0, None, None
    _floors = None

    def arc_here(self):
        """The Genome station you're walking about in, or None."""
        p = self.u.places.get(self.u.you.place)
        return p if self.mode == "deck" and not self.house and ours(p) else None

    def _arc_floor(self, p, level):
        """A deck as it is now; as it was, while the new one's being made; None if there's neither."""
        store, key = self.pic.store, deck_key(p, level)
        self._floors = {} if self._floors is None else self._floors
        now = self._floors.get((p.id, level))
        m = store.models.get(key)
        if m is None:
            store.ask(key, 0.0)
        elif now is None or now.model is not m:
            if "inside" in m.things or not getattr(m, "todo", None):
                now = self._floors[p.id, level] = Floor(m, level)
        if now is not None:
            now.model.used = store.now
            if level == 0:
                home = p.has.get("home")
                if home is not None:
                    homes.settle(home, looks.home_rooms(), looks.home_clear())
                if now.furnish(home) and self.deck is not None and self.deck.inn is now.interior:
                    self._arc_seats(p)
        return now

    def _arc_seats(self, p):
        """Furniture to sit on is among the deck's seats."""
        d = self.deck
        d.spots = [s for s in d.spots if s.room != "home"]
        if self.arc_level == 0 and p.has.get("home"):
            d.spots += seats_of(p.has["home"])

    def _arc_step(self):
        """Each frame on one of its decks: a module's finished, and there's more of it."""
        p = self.arc_here()
        if p is None:
            self.placing = self.placing if self._home_at()[0] is not None else None
            return
        m, d = self._arc_floor(p, self.arc_level), self.deck
        if m is None or d.inn is m.interior:
            return
        from procibattle import outland as O
        at = d.at if m.interior.floor(*d.at, 0.3) is not None else None
        n = O.Deck(m.interior, p.owner, p.seed + int(self.u.time // 900) + 31 * self.arc_level, at=at, yaw=d.yaw)
        n.pitch, self.deck, self.near, self.seat = d.pitch, n, None, None
        self._arc_seats(p)

    # ------------------------------------------------------------------ what's to be done there
    def _arc_near(self):
        """For _to_use_inside: "home" in your own apartment, or None."""
        home, rooms, _ = self._home_at()
        x, z = self.deck.at
        return "home" if home is not None and any(a <= x <= c and b <= z <= e for a, b, c, e in rooms) else None

    def _home_at(self):
        """(the home that's yours where you are, or None; its rooms; what's to be kept clear there)."""
        if self.home_here() is not None:  # (in a city)
            what = self.door.what
            return self.home_here(), cityrooms.home_rooms(what, self.level), cityrooms.home_clear(what, self.level)
        if self.flag_here():
            from andopy_gui.maker import cosmos_prometheus
            from procibattle.hifi import flagship
            return cosmos_prometheus.quarters(self.u), flagship.home_rooms(), flagship.home_clear()
        p = self.arc_here()
        yours = p is not None and p.owner == "you" and not self.arc_level
        return p.has["home"] if yours else None, looks.home_rooms(), looks.home_clear()

    def _arc_words(self, t):
        """What's by you, for the prompt, or None if it's none of this."""
        if t == "home":
            return "see to your quarters" if self.flag_here() else "see to the apartment"
        if self.arc_here() is None:
            return None
        what = getattr(t, "what", "")
        if what == "lift":
            return "take the turbolift"
        if getattr(t, "kind", "") == "console" and (what in MACHINES or getattr(t, "room", "") == "command"):
            return (f"look at the {A.MODULES[what]['name'].lower()}" if what in MACHINES
                    else "see how the station's doing")
        return None

    def _arc_use(self, t):
        """Whether that was one of these, and has been seen to."""
        if self._arc_words(t) is None:
            return False
        what = "home" if t == "home" else t.what
        if what in MACHINES:
            x, z = self.deck.at
            some = [m for m in A.modules_of(self.arc_here()) if m.kind == what and m.y == self.arc_level]
            m = min(some, key=lambda m: math.dist((m.x * A.CELL, m.z * A.CELL - looks.END), (x, z)), default=None)
            if m is not None:
                self._arc_state()["at"] = m.at
        self.open({"home": "Home", "lift": "Lift"}.get(what, "Station"))
        return True

    def ride(self, cell):
        """Into the lift, and out of it at another."""
        p = self.arc_here()
        level, name = cell[1], "lift" if tuple(cell) == (0, 0, 0) else f"turbolift {cell[0]} {cell[2]}"

        def there():
            m = self._arc_floor(p, level)
            if m is None or self.arc_here() is not p:
                return m is not None
            from procibattle import outland as O
            s = next(s for s in m.interior.spots if s.what == "lift" and s.room == name)
            self.arc_level, at = level, (s.at[0], s.at[-1])
            d = next(d for d in m.interior.doors if name in d["rooms"])  # (you look the way out)
            to = (d["at"], (d["lo"] + d["hi"]) / 2) if d["axis"] == "z" else ((d["lo"] + d["hi"]) / 2, d["at"])
            self.deck = O.Deck(m.interior, p.owner, p.seed + int(self.u.time // 900) + 31 * level, at=at,
                               yaw=math.atan2(to[0] - at[0], to[1] - at[1]))
            self.near = None
            self._arc_seats(p)
            self.sound("chirp", 0.25, 1.4)
            return True
        self.sound("lever", 0.4, 0.7)
        self._dim(there, "One moment")

    # ------------------------------------------------------------------ furniture
    def arc_aimed(self):
        """((x, z, turn) where what's in your hands would go, why it can't or "")."""
        d, q, (home, rooms, clear) = self.deck, self.placing, self._home_at()
        far = max(0.9, min(6.0, 1.66 / max(0.2, math.tan(max(0.05, -d.pitch))))) if d.pitch < -0.05 else 3.2
        if q["kind"] in homes.HUNG:
            far = 4.5
        at = d.at[0] + math.sin(d.yaw) * far, d.at[1] + math.cos(d.yaw) * far
        r = next((r for r in rooms if r[0] <= d.at[0] <= r[2] and r[1] <= d.at[1] <= r[3]), rooms[0])
        at = max(r[0] + 0.01, min(r[2] - 0.01, at[0])), max(r[1] + 0.01, min(r[3] - 0.01, at[1]))
        x, z, turn = homes.snap(q["kind"], rooms, at, q["turn"])
        why = homes.fits(home, rooms, q["kind"], (x, z), turn, clear, q["i"])
        if not why and q["kind"] not in homes.FLAT and q["kind"] not in homes.HUNG:
            w, e = homes._sides(q["kind"], turn)
            if abs(d.at[0] - x) < w + 0.3 and abs(d.at[1] - z) < e + 0.3:
                why = "You're standing there"
        return (x, z, turn), why

    def carry(self, kind, colour=0, i=None):
        """Furniture to be put somewhere: new, or (i) what's there already."""
        t = self._home_at()[0]["things"][i] if i is not None else None
        self.placing = {"kind": kind, "colour": colour, "i": i, "turn": t[3] if t else 0.0}
        self.shut()

    def put_down(self):
        """Where you're looking. Whether it's there."""
        q = self.placing
        (x, z, turn), why = self.arc_aimed()
        home, rooms, clear = self._home_at()
        price = 0 if q["i"] is not None else homes.price(q["kind"])
        if not why and price > self.u.you.money:
            why = "You can't pay for that"
        if why:
            self.note(why, False)
            self.sound("ui_error", 0.3)
            return False
        if q["i"] is not None:
            homes.move(home, rooms, q["i"], (x, z), turn, clear)
        else:
            homes.put(home, rooms, q["kind"], (x, z), turn, q["colour"], clear)
            self.u.you.money -= price
            self.did("home", len(home["things"]))
        self.placing = None
        self.sound("dig", 0.3, 0.7)
        return True

    def _arc_hands(self):
        """The keys, with furniture in your hands. Whether there's any."""
        if self.placing is None:
            return False
        c = self.ctl
        if self._arc_near() is None:
            self.placing = None
            return False
        if c.tap("q", "x") or "h" in self.hits:
            self.placing = None
        elif c.tap("r") or "d" in self.hits:
            self.placing["turn"] = (self.placing["turn"] + 45.0) % 360
            self.sound("ui_click", 0.3)
        elif c.tap("e", "f", 1) or "i" in self.hits:
            self.put_down()
        self.near = None
        return True

    def _arc_prompt(self):
        """What it says then, and whether it's bad news; or None."""
        if self.placing is None:
            return None
        why = self.arc_aimed()[1]
        name = homes.CATALOGUE[self.placing["kind"]][0].lower()
        words = why or f"{self.press('e', 'E', 'USE')}: put the {name} here"
        return f"{words}      {self.press('r', 'R', 'RUN')}: turn it      {self.press('q', 'Q',
                                                                                      'VIEW')}: never mind", why

    def page_home(self, f):
        self._home_things(self._home_at()[0])

    def _home_things(self, home):
        """What there is to do to a home of yours: its paint, and what's in it."""
        from andopy_gui.maker.cosmos_menu import big, credits, off
        money = self.u.you.money
        g = self._arc_state()
        for label, key, some in (("Walls", "wall", homes.WALLS), ("Floor", "floor", homes.FLOORS)):
            imgui.set_next_item_width(200 * max(1.0, imgui.get_font_size() / 13.0))
            got, n = imgui.combo(label, home[key], list(some))
            if got:
                home[key] = n
                self.note("The painters are at it. A few seconds")
                self.sound("ui_confirm", 0.3)
        imgui.text_disabled(f"{len(home['things'])} things in here, worth {credits(homes.worth(home))} credits")
        big("Something new")
        got, n = imgui.combo("In", g["hue"], list(homes.COLOURS))
        g["hue"] = n if got else g["hue"]
        for group in homes.GROUPS:
            if not imgui.collapsing_header(group):
                continue
            for kind, (name, price, w, d, _, of, _) in homes.CATALOGUE.items():
                if of != group:
                    continue
                imgui.push_id(kind)
                off(price <= money and len(home["things"]) < homes.MOST)
                if imgui.small_button("Buy"):
                    self.carry(kind, g["hue"])
                imgui.end_disabled()
                imgui.same_line()
                imgui.text(f"{name}: {credits(price)}")
                imgui.same_line()
                imgui.text_disabled(f"{w:g} by {d:g} m")
                imgui.pop_id()
        big("What's here")
        gone = None
        for i, (kind, *_) in enumerate(home["things"]):
            imgui.push_id(i)
            if imgui.small_button("Move"):
                self.carry(kind, home["things"][i][4], i)
            imgui.same_line()
            if imgui.small_button(f"Sell: {credits(homes.price(kind) * homes.BACK)}"):
                gone = i
            imgui.same_line()
            imgui.text(homes.CATALOGUE[kind][0])
            imgui.pop_id()
        if gone is not None:
            self.u.you.money += homes.price(homes.take(home, gone)) * homes.BACK
            self.sound("coin", 0.35)

    def page_lift(self, f):
        """Where to."""
        p = self.arc_here()
        x, z = self.deck.at
        for name, c in self.u.lift_stops(p):
            here = c[1] == self.arc_level and math.dist((c[0] * A.CELL, c[2] * A.CELL - looks.END), (x, z)) < 21
            imgui.begin_disabled(here)
            if imgui.button(f"{name}{'  (you are here)' if here else ''}###{c}", (-1, 38)):
                self.shut()
                self.ride(c)
            imgui.end_disabled()

    # ------------------------------------------------------------------ the station's page
    def _arc_pages(self):
        out = [("Station", self.page_station)] if any(ours(p) and p.owner == "you"
                                                      for p in self.u.places.values()) else []
        if (self.arc_here() is not None or self.flag_here()) and self._arc_near():
            out.insert(0, ("Home", self.page_home))
        if self.arc_here() is not None:
            if getattr(self.near, "what", "") == "lift":
                out.insert(0, ("Lift", self.page_lift))
        return out

    def _arc_state(self):
        if self.arc is None:
            self.arc = {"id": "", "kind": "walkway", "level": 0, "at": None, "turn": 0, "look": 0, "hue": 0, "to": None}
        return self.arc

    def _arc_places(self, p, kind, level):
        """{cell: the ways round} where one could go, on a deck."""
        g, rows = self._arc_state(), str(p.has.get("modules"))
        if g.get("known") != (p.id, kind, level, rows):
            some = A.modules_of(p)
            taken = {c for m in some for c in A.cells(m.kind, m.at, m.turn)}
            want = {c for c in A.PORTS if c[1] == level}
            for m in A.reached(some):
                if m.walk:
                    want |= {(m.x + dx, m.y, m.z + dz) for dx, dz in A.WAYS if m.y == level}
                    if m.kind == "turbolift" == kind and abs(m.y - level) == 1:
                        want.add((m.x, level, m.z))
            free = {c: t for c in sorted(want - taken) if (t := self.u.turns_for(p, kind, c))}
            g["known"], g["free"] = (p.id, kind, level, rows), free
        return g["free"]

    def page_station(self, f):
        from andopy_gui.maker.cosmos_assets import pick
        u, g = self.u, self._arc_state()
        k = max(1.0, imgui.get_font_size() / 13.0)
        mine = {p.id: p.name for p in u.places.values() if ours(p) and p.owner == "you"}
        here = self.arc_here()
        if g["id"] not in mine:
            g["id"] = here.id if here is not None and here.id in mine else next(iter(mine))
        if len(mine) > 1:
            imgui.set_next_item_width(260 * k)
            g["id"] = pick("Station", g["id"], mine)
        p = u.places[g["id"]]
        imgui.set_next_item_width(220 * k)
        got, name = imgui.input_text(f"in {u.systems[p.system].name}###called", p.name)
        if got:
            p.name = name[:28] or p.name
        room, full = u.ship_room(p)
        words = f"Hull {p.hull * 100:.0f}%. Ships in: {full} of {room}. Turrets with somebody in them: " \
                f"{sum(m.crew for m in A.modules_of(p))} of {u.gunners(p)} who could be."
        if p.has.get("guard"):
            words += f" {int(p.has['guard'])} marines."
        imgui.text_wrapped(words)
        if A.quality(p) < 1.0:
            imgui.text_colored(GOLD, f"She was put right, not made: she does {A.quality(p) *
                                                                              100:.0f}% of what a new one "
                               "does, and can never leave this system.")
        self._arc_stock(p)
        if u.has_module(p, "drive"):
            self._arc_drive(p)
        if u.has_module(p, "gate"):
            from andopy_gui.maker.cosmos_menu import big, off
            self._gate_of(p, off, big)
        self._arc_grid(f, p, k)
        if u.most_lines(p) and imgui.collapsing_header("What the factories make", imgui.TreeNodeFlags_.default_open):
            self._lines_of(p)
        if u.is_yard(p, "study") and imgui.collapsing_header("Yard and skunkworks", imgui.TreeNodeFlags_.default_open):
            self._yard_of(p)
            for kind, style, who in u.may_spy(p):
                imgui.push_id(f"{kind}{style}")
                if imgui.small_button("Send drones"):
                    self.sound("chirp" if u.spy(p, kind, style) else "ui_error", 0.35)
                imgui.same_line()
                imgui.text(f"to look into the {ds.called(kind)} of {FACTIONS[who]['name']} that's about")
                imgui.pop_id()

    def _arc_stock(self, p):
        """What's there to build with, and what you could put in."""
        from andopy_gui.maker.cosmos_menu import off
        u = self.u
        here = u.you.place == p.id and u.ship.place == p.id
        for i, g in enumerate(A.PLAN_OF):
            have, mine = p.stock.get(g, 0.0), int(u.ship.cargo.get(g, 0.0)) if here else 0
            if i:
                imgui.same_line()
            imgui.text(f"{GOODS[g][0]}: {have:.0f} t  ")
            if mine:
                imgui.same_line()
                n = min(LUMPS, mine, int(p.room.get(g, 0.0) - have))
                off(n > 0)
                if imgui.small_button(f"Put in {max(n, 0)}###in{g}"):
                    u.sell(g, n)
                    self.sound("pickup", 0.35)
                imgui.end_disabled()

    def _arc_drive(self, p):
        from andopy_gui.maker.cosmos_assets import pick
        from andopy_gui.maker.cosmos_menu import off
        u, g = self.u, self._arc_state()
        if p.has.get("leap"):
            to, left = p.has["leap"]
            imgui.text_colored(GOLD, f"Going to {u.systems[to].name} in {left:.0f} seconds")
            imgui.progress_bar(1.0 - left / A.SPOOL, (-1, 6), "")
            return
        some = {s.id: s.name for s in u.systems if s.seen and s.id != p.system}
        if not some:
            return
        imgui.set_next_item_width(220 * max(1.0, imgui.get_font_size() / 13.0))
        g["to"] = pick("Take the station to", g["to"], some)
        why = u.may_leap(p, g["to"])
        imgui.same_line()
        off(not why)
        if imgui.button(f"Go: {u.leap_cost(p, g['to'])} t of energy modules") and u.leap(p, g["to"]):
            self.sound("shield_up", 0.5, 0.6)
        imgui.end_disabled()
        if why:
            imgui.text_colored(RED, why)

    def _arc_grid(self, f, p, k):
        """A deck from above, the hangar's mouth at the top."""
        g = self._arc_state()
        some = A.modules_of(p)
        decks = sorted({0, *(y for m in some for _, y, _ in A.cells(m.kind, m.at, m.turn)),
                        *(m.y + d for m in some if m.kind == "turbolift" for d in (-1, 1) if abs(m.y + d) <= A.LEVELS)},
                       reverse=True)
        got = self._row({y: "Main deck" if y == 0 else f"Deck {y:+d}" for y in decks}, g["level"], "deck")
        if got is not None:
            g["level"], g["at"] = got, None
        level = g["level"]
        free = self._arc_places(p, g["kind"], level)
        wide = imgui.get_content_region_avail()[0]
        beside = wide > 620 * k
        cols, rows = 2 * A.FAR + 1, A.FRONT - A.BACK + 1
        c = max(9.0, min((wide * (0.58 if beside else 1.0)) / cols, f.height * 0.52 / rows))
        x0, y0 = imgui.get_cursor_screen_pos()
        imgui.invisible_button("deck", (cols * c, rows * c))
        dl, mouse = imgui.get_window_draw_list(), imgui.get_mouse_pos()

        def box(q, colour, a=1.0, r=2.0, pad=1.0):
            x, z = x0 + (q[0] + A.FAR) * c, y0 + (A.FRONT - q[2]) * c
            dl.add_rect_filled((x + pad, z + pad), (x + c - pad, z + c - pad), hud.col(colour, a), r)

        dl.add_rect_filled((x0, y0), (x0 + cols * c, y0 + rows * c), hud.col((8, 12, 20)), 4)
        for x in range(-2, 3):
            for z in range(A.CORE[2][0], A.CORE[2][1] + 1):
                if A.in_core((x, level, z)):
                    box((x, level, z), (112, 104, 92), r=0, pad=0)
        for q in free:
            box(q, (60, 160, 90), 0.55)
        done = A.reached(some)
        for m in some:
            hue = HUES.get(m.kind, (150, 150, 165))
            here = [q for q in A.cells(m.kind, m.at, m.turn) if q[1] == level]
            for q in here:
                box(q, hue, (0.95 if m.done else 0.40) * (1.0 if m in done else 0.5), 1.0, 0.0 if not m.walk else 1.0)
            if m.y == level and not m.walk:  # its door
                dx, dz = A.WAYS[m.turn]
                x, z = x0 + (m.x + A.FAR + 0.5 - dx * 0.4) * c, y0 + (A.FRONT - m.z + 0.5 + dz * 0.4) * c
                dl.add_circle_filled((x, z), c * 0.2, hud.col((240, 230, 210)))
            if here and SHORT[m.kind]:
                x = sum(q[0] for q in here) / len(here) + A.FAR + 0.5
                z = A.FRONT - sum(q[2] for q in here) / len(here) + 0.5
                size_ = min(13 * k, c * (0.52 if m.walk else 0.9))
                if size_ > 6:
                    hud.text(dl, (x0 + x * c, y0 + z * c), (250, 250, 250), SHORT[m.kind], size_, centre=True)
        at = g["at"]
        chosen = next((m for m in some if at in A.cells(m.kind, m.at, m.turn)), None) if at else None
        if chosen is not None:
            for q in A.cells(chosen.kind, chosen.at, chosen.turn):
                if q[1] == level:
                    x, z = x0 + (q[0] + A.FAR) * c, y0 + (A.FRONT - q[2]) * c
                    dl.add_rect((x, z), (x + c, z + c), hud.col((255, 255, 255)), 0.0, 1.5)
        elif at in free:
            if g["turn"] not in free[at]:
                g["turn"] = free[at][0]
            for q in A.cells(g["kind"], at, g["turn"]):
                if q[1] == level:
                    box(q, (255, 214, 120), 0.8)
        if imgui.is_item_clicked():
            q = int((mouse[0] - x0) // c) - A.FAR, level, A.FRONT - int((mouse[1] - y0) // c)
            if q == at and q in free:
                self._arc_turn(free[q])
            g["at"] = q
        here = self.arc_here()
        if here is not None and here.id == p.id and level == self.arc_level:  # you
            x = self.deck.at[0] / A.CELL + A.FAR + 0.5
            z = A.FRONT - (self.deck.at[1] + looks.END) / A.CELL + 0.5
            dl.add_circle_filled((x0 + x * c, y0 + z * c), 3.5 * k, hud.col((255, 90, 90)))
        if beside:
            imgui.same_line()
        imgui.begin_child("module", (0, rows * c if beside else 230 * k))
        self._arc_chosen(p, chosen) if chosen is not None else self._arc_new(p, free)
        imgui.end_child()

    def _arc_turn(self, some):
        g = self._arc_state()
        g["turn"] = some[(some.index(g["turn"]) + 1) % len(some)] if g["turn"] in some else some[0]

    def _arc_new(self, p, free):
        """What to build, and where."""
        from andopy_gui.maker.cosmos_assets import pick
        from andopy_gui.maker.cosmos_menu import off
        u, g = self.u, self._arc_state()
        imgui.push_item_width(-1)
        g["kind"] = kind = pick("###what", g["kind"], {n: m["name"] for n, m in A.MODULES.items()})
        m = A.MODULES[kind]
        if kind == "factory":
            g["look"] = pick("###look", g["look"], dict(enumerate(A.LOOKS)))
        imgui.pop_item_width()
        imgui.text_wrapped(m["about"] + ".")
        need = ", ".join(f"{GOODS[q][0].lower()} {n:g} t" for q, n in u.cost_of_module(kind).items())
        most = f" Up to {m['most']}." if m["most"] else ""
        self._dim_words(f"Takes {need}, and {m['time']} seconds. {m['wide']} by {m['long']} across, "
                        f"{1 + m['up'] + m['down']} high.{most}")
        spots = list(free)
        off(bool(spots))
        if imgui.button("Next place"):
            g["at"] = spots[(spots.index(g["at"]) + 1) % len(spots)] if g["at"] in free else spots[0]
        imgui.end_disabled()
        at = g["at"]
        if at in free and len(free[at]) > 1:
            imgui.same_line()
            if imgui.button("Turn it"):
                self._arc_turn(free[at])
        if not spots:
            why = m["most"] and sum(o.kind == kind for o in A.modules_of(p)) >= m["most"]
            imgui.text_colored(GOLD, "It has all of those it can take." if why else "It fits nowhere on this deck.")
            return
        if at not in free:
            imgui.text_disabled("The green places are where its door could be.")
            return
        why = u.may_raise(p, kind, at, g["turn"])
        off(not why)
        if imgui.button("Build it here", (-1, 36)):
            self.raise_there(p, kind, at, g["turn"], g["look"] if kind == "factory" else 0)
        imgui.end_disabled()
        if why:
            self._dim_words(why, RED)

    @staticmethod
    def _dim_words(text, colour=(0.55, 0.57, 0.60, 1.0)):
        imgui.push_text_wrap_pos(0.0)
        imgui.text_colored(colour, text)
        imgui.pop_text_wrap_pos()

    def raise_there(self, p, kind, at, turn=0, look=0):
        m = self.u.raise_module(p, kind, at, turn, look)
        if m is None:
            self.sound("ui_error", 0.3)
            return None
        self.sound("arc_weld", 0.4)
        self.did("module", len(A.modules_of(p)))
        return m

    def _arc_chosen(self, p, m):
        """One that's there."""
        from andopy_gui.maker.cosmos_menu import big, off
        u, g = self.u, self._arc_state()
        big(A.MODULES[m.kind]["name"] + (f": {A.LOOKS[m.look % 3].lower()}" if m.kind == "factory" else ""))
        imgui.text_wrapped(A.MODULES[m.kind]["about"] + ".")
        if not m.done:
            imgui.progress_bar(1.0 - m.left / A.MODULES[m.kind]["time"], (-1, 8), "")
            first = next(o for o in A.modules_of(p) if not o.done)
            imgui.text_disabled(f"{m.left:.0f} seconds to go" if first.at == m.at else "Waits for the one before")
        if m.kind == "turret":
            off(m.crew or u.gunners(p) > sum(o.crew for o in A.modules_of(p)))
            got, on = imgui.checkbox("Somebody in it", m.crew)
            imgui.end_disabled()
            if got:
                u.man(p, m, on)
                self.sound("lever", 0.3)
            self._dim_words("Gunners and marines posted here take turns in them. By itself it shoots wide.")
        here = self.arc_here()
        inside = here is not None and here.id == p.id and self.arc_level == m.y and \
            math.dist((m.x * A.CELL, m.z * A.CELL - looks.END), self.deck.at) < 30
        why = "You're in it" if inside else u.may_raze(p, m)
        off(not why)
        if imgui.button("Take it away") and u.raze(p, m):
            g["at"] = None
            self.sound("dig", 0.4, 0.6)
        imgui.end_disabled()
        imgui.text_disabled(why or "Half of what it was made of is left.")
        if imgui.button("Build something else"):
            g["at"] = None

    # ------------------------------------------------------------------ the one adrift
    def page_karyon(self):
        """For page_mechs: what can be done about it, once it's found."""
        from andopy_gui.maker.cosmos_menu import big, off
        u = self.u
        p = u.karyon()
        if p is None or p.kind != "ruin":
            return
        big(f"{p.name}, adrift in {u.systems[p.system].name}")
        imgui.text_wrapped("A construction ship can put her right (Build, when you're by her): she'd do three quarters "
                           "of what she was made for, and never leave. Or a yard of yours can take her to "
                           "pieces to see how it's done, and then you can build new ones.")
        if imgui.button("Set a course###karyon"):
            self.set_course(("place", p.id))
        why = u.may_unravel(p)
        imgui.same_line()
        off(not why)
        if imgui.button("Take her apart, to learn how"):
            if u.unravel(p):
                self.sound("anvil", 0.4)
        imgui.end_disabled()
        imgui.text_disabled("Takes " + ", ".join(f"{GOODS[q][0].lower()} {n:g} t" for q, n in A.STUDY[0].items()) +
                            f" of the yard's, and {A.STUDY[1] / 60:.0f} minutes")
        if why:
            imgui.text_colored(GOLD, why)

    def _arc_event(self, e):
        """One of a Scene's events, if it's about this. Whether it was."""
        if e[0] == "karyon":
            p = self.u.places[e[1]]
            self.said("", "")
            self.say(f"{p.name}: a whole station, adrift", 5.0)
            self.note("See the Mechs page: what's said about Genome Corp")
            self.sound("discovery", 0.6, 0.7)
            self.did("karyon")
            self.course = None if self.course and self.course[0] == "find" else self.course
            self.save()
            return True
        if e[0] == "leapt":
            _, i, to, mine = e
            if mine:
                self.pic.arrive(self.sc)
                self.land, self.grounds, self.fade, self.shake = None, {}, 1.0, 1.0
                self.sound("warp_in", 0.6, 0.7)
                self.did("systems", sum(s.seen for s in self.u.systems))
            self.say(f"{self.u.places[i].name} is in {self.u.systems[to].name}", 4.0)
            self.did("leapt")
            return True
        return False


def solid(p, made, q):
    """Whether one of these has hull at a point of its own axes."""
    if made is not None and made.holds(np.array([q], float), 2.0)[0]:
        return True
    return any(all(a - 2.0 < v < b + 2.0 for v, a, b in zip(q, lo, hi)) for lo, hi in A.boxes(p))


__all__ = ["Arcology", "Floor", "Warden", "keys_of", "ours", "solid"]
