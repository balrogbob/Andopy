"""Asteroid stations in a space game (the rules: procibattle.anchorage): how one's drawn, part by part, down to what it
stands on; the halls of its first dock, from the locks at its arms; and the page where parts are joined on to it.

Anchored is a part of cosmos_view.Picture, Mooring of cosmos_game.Voyage. What it all looks like is
procibattle.hifi.anchors'."""
import math

import numpy as np

from andopy_gui import hud, imgui
from procibattle import anchorage as A
from procibattle import deepspace as ds
from procibattle.hifi import anchors as looks
from procibattle.hifi.geo import place
from procibattle.universe import GOODS

GOLD, RED, FINE = (1.0, 0.8, 0.4, 1.0), (1.0, 0.7, 0.4, 1.0), (0.6, 0.8, 0.65, 1.0)
AFAR = 40000.0                                           # metres: nothing of it's to be seen from further
LOCK = 2.6                                               # metres from a lock's door: when it can be used
HUES = {"dock": (90, 140, 190), "capital": (110, 130, 210), "factory": (180, 130, 60), "refinery": (190, 100, 70),
        "yard": (170, 150, 80), "solar": (70, 110, 190), "stores": (120, 120, 110), "quarters": (80, 150, 110),
        "turret": (190, 80, 70)}


def ours(p):
    return p is not None and p.kind == A.KIND


def deck_key(p):
    """Its halls, with a room for each kind of part that's finished."""
    first, *more = A.parts_of(p)
    return "anchor deck", p.looks, p.seed % 3, tuple(sorted({q.kind for q in more if q.done and q.kind != "dock"}))


def keys_of(p):
    """What to have before you're let out there."""
    return [deck_key(p)] + [("anchor", q.kind, p.looks, 0.2) for q in A.parts_of(p) if q.done]


class Halls:
    """Its rooms, as cosmos_game's _station_model gives a station's: .made.frame, .interior, .things."""

    def __init__(self, model):
        self.model, self.made, self.frame = model, self, looks.deck_frame()
        self.interior, self.things = model.interior, model.things


class Hull:
    """What can be touched of one: cosmos_walk takes it for an asteroid's rock. version: another when it's changed."""

    def __init__(self, store, p):
        self.store, self.p, self.some, self.version, self.sign = store, p, [], 0, None

    def update(self):
        p, have = self.p, []
        rows = [(q.kind, looks.place_of(q)) for q in A.parts_of(p) if q.done]
        rows += [("neck", place((0.0, -looks.NECK * i, 0.0))) for i in range(_necks(p))]
        for kind, M in rows:
            m = self.store.get(("anchor", kind, p.looks, 1.0), 3.0)
            if m is not None and "body" in m.things:
                have.append((m.things["body"], M))
        sign = tuple((id(t), *M[:3, 3]) for t, M in have)
        if sign != self.sign:
            self.sign, self.version, self.some = sign, self.version + 1, []
            for t, M in have:
                pos, idx = t.corners
                v = (np.asarray(pos, float) @ M[:3, :3].T + M[:3, 3])[np.asarray(idx, np.int64).reshape(-1, 3)]
                v = v.astype(np.float32)
                self.some.append((v, v.min(1), v.max(1)))
        return self if self.some else None

    def near(self, p, r):
        """Its triangles that may be within r of a place."""
        p = np.asarray(p, np.float32)
        out = []
        for v, lo, hi in self.some:
            if ((lo.min(0) < p + r) & (hi.max(0) > p - r)).all():
                out.append(v[((lo < p + r) & (hi > p - r)).all(1)])
        return np.concatenate(out).astype(float) if out else np.zeros((0, 3, 3))


def _necks(p):
    return int(math.ceil((A.neck(p) + A.PARTS[A.parts_of(p)[0].kind]["low"] * 0.7) / looks.NECK)) + 1


def solid(p, q):
    """Whether one has hull at a point of its own axes, near enough."""
    for lo, hi in A.boxes(p):
        if all(a - 2.0 < v < b + 2.0 for v, a, b in zip(q, lo, hi)):
            return True
    return False


# --------------------------------------------------------------------------- how it's drawn
class Anchored:
    """What a Picture has of it."""

    def _anchorage(self, sc, p, game, M, far):
        if far > AFAR * 2:
            return
        if game.mode == "deck" and game.house is None and game.u.you.place == p.id or \
                game.mode == "raid" and game.boards_station() == p.id:
            return                                       # (its halls are within it: there's nothing of this to be seen)
        n, ruin = len(self.outs), p.kind == "ruin"
        some = A.parts_of(p)
        for part in some:
            self._anchor_part(sc, p, part, M @ looks.place_of(part), ruin)
        if far < AFAR:
            self._anchor_neck(p, M)
        if ruin:
            return self._char(n)
        if sc.asked == p.id and (d := A.dock_for(p, sc.ship.spec["size"])) is not None:
            side = (1, -1)[sc.berth % 2]                 # lights to follow in
            for i in range(14):
                k = 0.35 + 0.65 * max(0.0, math.sin(self.time * 5 + i * 0.7))
                for z in (-14.0, 14.0):
                    at = d.out((side * (A.ARMS[d.kind] + 6.0 + 26.0 * i), 4.0 + 1.5 * i, z))
                    self.glow.dot((M @ np.array([*at, 1.0]))[:3], 3.0, (0.35 * k, k, 0.55 * k))

    def _anchor_part(self, sc, p, part, T, ruin):
        wide = A.PARTS[part.kind]["long"] + 2 * A.ARMS.get(part.kind, 0.0)
        mid = (T @ np.array([0.0, 0.0, 0.0 if part.kind in A.FIRST else wide / 2, 1.0]))[:3]
        far = float(np.linalg.norm(mid))
        if self.much(wide, far) < 0.002:
            return
        if ruin or not part.done:
            s = None
            for stage in (-1, ) if ruin else range(min(4, int(part.built * 5)), -1, -1):
                key = "anchor site", part.kind, p.looks, stage
                s = self.store.models.get(key)           # (till the next is made, the last)
                if s is not None and "body" in s.things:
                    s.used = self.store.now
                    break
                self.store.ask(key, 3.8)
                s = None
            if s is not None:
                self.outs.append((s.things["body"], T, {"macro": 6.0}))
            if far < 15000 and not ruin:
                q = A.PARTS[part.kind]
                self._welders(T @ place((0.0, 0.0, 0.0 if part.kind in A.FIRST else q["long"] / 2)),
                              (q["half"] * 0.8, q["high"] * 0.7, q["long"] * 0.45))
            return
        s = self.store.best(("anchor", part.kind, p.looks), self.much(wide, far), 4.0)
        if s is None or "body" not in s.things:
            return
        self.outs.append((s.things["body"], T, {"macro": s.made.macro}))
        if "turret" in s.things and far < 12000:
            for at, up, z in s.made.turrets:
                self.outs.append((s.things["turret"], T @ self._arc_aim(sc, T, at, up) @ np.diag([z, z, z, 1.0])))
        if far < 15000:
            for at, colour, blink in s.made.lights[:24]:
                if not blink or (self.time * 0.8 + at[0] * 0.01) % 1.0 < 0.14:
                    self.glow.dot((T @ np.array([*at, 1.0]))[:3], 1.5, [v * 0.6 for v in colour])
        if part.kind == "yard" and p.slips and p.slips[0][0] == "build":
            self._anchor_slip(p.slips[0], T, far)

    def _anchor_neck(self, p, M):
        """What it stands on, down into the rock."""
        s = self.store.get(("anchor", "neck", p.looks, 1.0), 3.9)
        if s is not None and "body" in s.things:
            high = A.neck(p)
            for i in range(_necks(p)):                   # (from the rock up: the last of it's within the dock)
                self.outs.append((s.things["body"], M @ place((0.0, looks.NECK * (i + 1) - high, 0.0)) if
                                  looks.NECK * (i + 1) < high else M, {"macro": 4.0}))
                if looks.NECK * (i + 1) >= high:
                    break
        s = self.store.get(("anchor", "foot", p.looks, 1.0), 3.9)
        if s is not None and "body" in s.things:
            self.outs.append((s.things["body"], M @ place((0.0, -A.neck(p), 0.0)), {"macro": 4.0}))

    def _anchor_slip(self, slip, T, far):
        """The ship that's being built."""
        _, kind, style, left, whole, _ = slip
        at, room = looks.YARD
        long = ds.spec_of(kind)["long"]
        k = min(1.0, room / long)
        s = self.store.get(("arc hull", kind, style, min(4, int((1.0 - left / max(whole, 1e-6)) * 5))), 3.8)
        if s is not None and "body" in s.things:
            self.outs.append((s.things["body"], T @ place(at, size=k), {"macro": long / 40.0}))
        if far < 15000:
            self._welders(T @ place(at), (long * k * 0.10, long * k * 0.06, long * k * 0.45))


# --------------------------------------------------------------------------- on foot, and the page
class Mooring:
    """What a Voyage has of it."""
    _halls = _hulls_of = anchor = None

    def anchor_here(self):
        """The asteroid station you're walking about in, or None."""
        p = self.u.places.get(self.u.you.place)
        return p if self.mode == "deck" and not self.house and ours(p) else None

    def _anchor_halls(self, p):
        """Its halls as they are now; as they were, while the new ones are made; None if there are neither."""
        store, key = self.pic.store, deck_key(p)
        self._halls = {} if self._halls is None else self._halls
        m, now = store.models.get(key), self._halls.get(p.id)
        if m is None:
            store.ask(key, 0.0)
        elif (now is None or now.model is not m) and "inside" in m.things:
            now = self._halls[p.id] = Halls(m)
        if now is not None:
            now.model.used = store.now
        return now

    def anchor_hull(self, p):
        """What there is to take hold of, outside."""
        self._hulls_of = {} if self._hulls_of is None else self._hulls_of
        h = self._hulls_of.get(p.id)
        if h is None or h.p is not p or h.store is not self.pic.store:
            h = self._hulls_of[p.id] = Hull(self.pic.store, p)
        return h.update()

    def _anchor_step(self):
        """Each frame in one: a part's finished, and there's a room more."""
        p = self.anchor_here()
        m = self._anchor_halls(p) if p is not None else None
        d = self.deck
        if m is None or d is None or d.inn is m.interior:
            return
        from procibattle import outland as O
        at = d.at if m.interior.floor(*d.at, 0.3) is not None else None
        n = O.Deck(m.interior, p.owner, p.seed + int(self.u.time // 900), at=at, yaw=d.yaw)
        n.pitch, self.deck, self.near, self.seat = d.pitch, n, None, None

    def _gate(self, p):
        """The lock that your ship's at, in the halls' own axes."""
        return looks.GATES[self._quay(self.mates.me if self.mates is not None else 0)[0] < 0]

    def _anchor_near(self, p):
        """ "ship" by the lock she's at, "rock" by the other (if there's anything down there), or None."""
        here = self._gate(p)
        for g in looks.GATES:
            if math.dist(self.deck.at, g) < LOCK:
                return "ship" if g is here else "rock" if not self.sc.may_step_off() else None
        return None

    def _to_rock(self):
        """Down to the base, in your suit."""
        if not self.sc.step_off():
            self.say(self.sc.may_step_off() or "Not now")
            self.sound("ui_error", 0.3)
            return
        self.parked, self.mode, self.deck, self.house, self.talking = False, "fly", None, None, None
        self.view, self.near, self.aim, self.lag = "eyes", None, [0.0, 0.0], None

    def _up_to_station(self):
        """From the rock to the station, where you left your ship. Whether it's that."""
        p = self.sc.left_at()
        if p is None or not self.sc.back_up(p):
            return False
        self.sound("lever", 0.4, 0.7)
        return True

    # ------------------------------------------------------------------ the page
    def _anchor_pages(self):
        some = any(A.is_one(p) and p.kind != "ruin" and p.owner == "you" for p in self.u.places.values())
        return [("Asteroid station", self.page_anchor)] if some else []

    def _anchor_state(self):
        if self.anchor is None:
            self.anchor = {"id": "", "kind": "factory", "at": None}
        return self.anchor

    def page_anchor(self, f):
        from andopy_gui.maker.cosmos_assets import pick
        u, g = self.u, self._anchor_state()
        k = max(1.0, imgui.get_font_size() / 13.0)
        mine = {p.id: p.name for p in u.places.values() if A.is_one(p) and p.kind != "ruin" and p.owner == "you"}
        if g["id"] not in mine:
            g["id"], g["at"] = u.you.place if u.you.place in mine else next(iter(mine)), None
        if len(mine) > 1:
            imgui.set_next_item_width(260 * k)
            g["id"] = pick("Which", g["id"], mine)
        p = u.places[g["id"]]
        imgui.set_next_item_width(220 * k)
        got, name = imgui.input_text(f"in {u.systems[p.system].name}###anchored", p.name)
        if got:
            p.name = name[:28] or p.name
        self._anchor_work(p)
        if p.kind == A.KIND:
            self._anchor_kinds(p, g)
        self._anchor_plan(f, p, g, k)
        self._anchor_chosen(p, g)
        if p.kind != A.KIND:
            return
        if u.most_lines(p) and imgui.collapsing_header("What the factories make", imgui.TreeNodeFlags_.default_open):
            self._lines_of(p)
        if u.is_yard(p) and imgui.collapsing_header("Ships", imgui.TreeNodeFlags_.default_open):
            self._yard_of(p)

    def _anchor_work(self, p):
        """What's being built, and what's short."""
        q = next((q for q in A.parts_of(p) if not q.done), None)
        if q is None:
            return
        imgui.text(f"{A.PARTS[q.kind]['name']}: {q.built * 100:.0f}%")
        imgui.progress_bar(q.built, (-1, 6), "")
        lack = self.u.part_lacks(p)
        if lack:
            imgui.text_colored(RED, "Still to be brought: " +
                               ", ".join(f"{math.ceil(n)} t {GOODS[g][0].lower()}" for g, n in lack.items()))
        else:
            imgui.text_colored(FINE, "All it takes is here")
        imgui.text_wrapped("It's built out of its own stores, and the holds of your ships that are here"
                           if p.kind == A.KIND else "It's built out of the holds of your ships that are here")

    def _anchor_kinds(self, p, g):
        """The parts there are: one's chosen."""
        got = self._row({n: m["name"] for n, m in A.PARTS.items()}, g["kind"], "part")
        if got is not None:
            g["kind"], g["at"] = got, None
        m = A.PARTS[g["kind"]]
        imgui.text_wrapped(f"{m['name']}: {m['about'][0].lower()}{m['about'][1:]}.")
        imgui.text_disabled(", ".join(f"{math.ceil(n)} t {GOODS[q][0].lower()}"
                                      for q, n in self.u.cost_of_part(g["kind"]).items()) +
                            f". {m['time'] / 60:.0f} minutes, or less with a construction ship by it")

    def _anchor_plan(self, f, p, g, k):
        """It from the side, and where the part that's chosen would go."""
        u, some = self.u, A.parts_of(p)
        free = u.free_slots(p, g["kind"]) if p.kind == A.KIND and p.owner == "you" else []
        new = [(s, A.would(p, g["kind"], s).box) for s in free]
        boxes = [q.box for q in some] + [b for _, b in new]
        z0, z1 = min(b[0][2] for b in boxes) - 20, max(b[1][2] for b in boxes) + 20
        y0, y1 = min(b[0][1] for b in boxes) - 50, max(b[1][1] for b in boxes) + 20
        wide = imgui.get_content_region_avail()[0]
        c = min(wide / (z1 - z0), f.height * 0.42 / (y1 - y0), 1.4 * k)
        x, y = imgui.get_cursor_screen_pos()
        imgui.invisible_button("plan", (max(1.0, (z1 - z0) * c), max(1.0, (y1 - y0) * c)))
        hit, mouse, dl = imgui.is_item_clicked(), imgui.get_mouse_pos(), imgui.get_window_draw_list()
        over = None

        def rect(b):
            return x + (b[0][2] - z0) * c, y + (y1 - b[1][1]) * c, x + (b[1][2] - z0) * c, y + (y1 - b[0][1]) * c

        def on(r):
            return r[0] <= mouse[0] <= r[2] and r[1] <= mouse[1] <= r[3] and imgui.is_item_hovered()

        dl.add_rect_filled((x, y), (x + (z1 - z0) * c, y + (y1 - y0) * c), hud.col((8, 12, 20)), 4)
        r = rect(((0, y0, z0), (0, A.LOW, z1)))          # the rock, and the neck
        dl.add_rect_filled((r[0], r[1] + 8 * c), (r[2], r[3]), hud.col((70, 62, 54)), 4)
        n = rect(((0, A.LOW - 8, -8), (0, 0, 8)))
        dl.add_rect_filled(n[:2], n[2:], hud.col((120, 120, 125)))
        for i, q in enumerate(some):
            r = rect(q.box)
            hue = hud.col(HUES[q.kind], 0.35 + 0.6 * q.built)
            dl.add_rect_filled((r[0] + 1, r[1] + 1), (r[2] - 1, r[3] - 1), hue, 3)
            if g["at"] == i:
                dl.add_rect(r[:2], r[2:], hud.col((255, 235, 170)), 3, 2.0)
            if r[2] - r[0] > 44 * k:
                name = A.PARTS[q.kind]["name"]
                wide = imgui.calc_text_size(name)[0] / max(1.0, imgui.get_font_size())
                hud.text(dl, (r[0] + 4 * k, r[1] + 4 * k), (240, 244, 250), name,
                         min(11 * k, (r[2] - r[0] - 8 * k) / wide))
            if on(r):
                over = i
        for s, b in sorted(new, key=lambda e: -(e[1][1][2] - e[1][0][2])):
            r = rect(b)
            hot = on(r) and over is None
            dl.add_rect_filled(r[:2], r[2:], hud.col((90, 220, 130), 0.34 if hot else 0.12), 3)
            dl.add_rect(r[:2], r[2:], hud.col((110, 240, 150), 0.9), 3, 1.5)
            over = ("new", s) if hot else over
        if hit and over is not None:
            if isinstance(over, tuple):
                self.join_part(p, g["kind"], over[1])
            else:
                g["at"] = None if g["at"] == over else over
        for i, s in enumerate(free):                     # (for hands that can't be that exact)
            imgui.push_id(f"slot{i}")
            part = some[s[0]]
            where = {"fore": "before", "aft": "behind", "top": "on top of", "end": "at the end of",
                     "roof": "on the roof of"}[s[1]]
            if i and i % 2:
                imgui.same_line()
            which = A.PARTS[part.kind]["name"].lower() + (f" ({s[0] + 1})" if s[0] else "")
            if imgui.button(f"Join it {where} the {which}"):
                self.join_part(p, g["kind"], s)
            imgui.pop_id()
        if p.kind == A.KIND and not free:
            why = {u.may_join(p, g["kind"], (i, n)) for i, q in enumerate(some) for n in A.slots_of(q)}
            imgui.text_colored(RED, next((w for w in sorted(why, key=len, reverse=True) if "take" in w), "") or
                               "There's nowhere on it for one")

    def _anchor_chosen(self, p, g):
        """One that's there."""
        u, some = self.u, A.parts_of(p)
        if g["at"] is None or g["at"] >= len(some):
            return
        q = some[g["at"]]
        m = A.PARTS[q.kind]
        imgui.text_colored(GOLD, m["name"])
        imgui.text_wrapped(m["about"] + ".")
        why = u.may_part(p, g["at"])
        imgui.begin_disabled(bool(why))
        if imgui.button("Take it away: half of what it's made of is left") and u.part_with(p, g["at"]):
            g["at"] = None
            self.sound("dig", 0.4, 0.7)
        imgui.end_disabled()
        if why:
            imgui.text_disabled(why)

    def join_part(self, p, kind, slot):
        """Begins one. Whether it did."""
        why = self.u.may_join(p, kind, slot)
        if why or not self.u.join(p, kind, slot):
            self.note(why or "Not there", False)
            self.sound("ui_error", 0.3)
            return False
        self._anchor_state()["at"] = None
        self.sound("arc_weld", 0.4)
        self.did("part", len(A.rows(p)))
        return True


__all__ = ["Anchored", "Halls", "Hull", "Mooring", "deck_key", "keys_of", "ours", "solid"]
