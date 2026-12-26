"""The editor's stealth side (mode "stealth"): the Game tab's fields (who you are), the Jobs tab (each one's building,
what's to be fetched, who's about and what's in the satchel) and, on the right, the chosen job's building from above,
lit as it will be. Drag a guard, or a place on their round, to lay the round out by hand. Tap a room to turn its light
on or off, to say what's to be fetched from it, to have a camera watch it, or to put it on somebody's round; tap a
green door to come in by it. Play here breaks in.
"""

import json
import math

import numpy as np

from andopy_gui import imgui, scene
from andopy_gui.maker import project as proj
from andopy_gui.maker import stages_edit, stealth
from andopy_gui.maker.stages_edit import col, combo
from procibattle import stealth as S

HEROES = {"you": "Dark leathers, ponytail", "hood": "Dark leathers", "coat": "Leather jacket", "suit": "Smart jacket",
          "runner": "Tracksuit"}
PALS = {"papa": "An older man", "gran": "An old hand in a cardigan", "professor": "Somebody in a suit",
        "nurse": "A medic", "coat": "Somebody in leather"}
ROUTES = ((1.0, 0.62, 0.30), (0.45, 0.75, 1.0), (0.75, 1.0, 0.45), (1.0, 0.50, 0.75), (0.85, 0.80, 0.40),
          (0.60, 0.55, 1.0), (0.40, 0.95, 0.85), (1.0, 0.40, 0.35), (0.80, 0.80, 0.85))
LEVELS = {"": "The player's choice", **{k: v["title"] for k, v in S.LEVELS.items()}}
PLACED = {"locker": ((0.45, 0.62, 0.80), "L"), "vent": ((0.60, 0.60, 0.66), "V"), "fuse": ((0.95, 0.80, 0.25), "F"),
          "console": ((0.50, 0.85, 0.90), "C"), "loot": ((0.80, 0.65, 0.95), "")}


class Designer(stages_edit.Canvas):
    """The editor's stealth side (see the module doc). On its plane x goes right and z down."""

    PART, STAGES, DEFAULTS = "stealth", "jobs", proj.DEFAULTS_STEALTH_JOB
    KIND, TAB = "job", "Jobs"
    SCRIPT = '''"""This game's hooks: the game is a maker.stealth_play.Nights, and game.night a stealth.Mission."""


def on_task(game, label, left):
    if not left:
        game.say("That's everything. Out the way you came!")


def on_caught(game, why):
    game.flags["caught"] = game.flags.get("caught", 0) + 1
'''

    def __init__(self, editor):
        super().__init__(editor)
        self.picked, self.grab = None, (0.0, 0.0)       # ("guard", which, which place), ("room", id) or ("door", id)
        self.worker, self.art, self.fitted = stages_edit.Worker(8), {}, None
        self.m, self.wrong = None, []                   # the night last made, and what's wrong with it

    def settings(self):
        return stealth.settings(self.ed.project)

    def chosen(self):
        super().chosen()
        self.picked = self.m = None

    # ---- the building as it is
    def made(self):
        """The chosen job's night: the last one made, while another's being made (None before the first)."""
        spec = self.spec
        if stealth.problems(spec) or self.held:         # (not while something's being dragged about)
            return self.m
        key = stealth.key(spec) + repr(spec["limit"])

        def make(plan=json.loads(json.dumps(spec))):
            try:
                m = stealth.mission(plan)
            except ValueError:
                return None, stealth.check(plan)
            return m, stealth.check(plan, m)
        got = self.worker.ask(key, make)
        if got is not None:
            m, self.wrong = got
            if m is not None:
                here = m.site.kind, m.site.variant, m.site.seed
                if here != self.fitted:
                    self.scale, self.fitted = None, here
                self.m = m
        return self.m

    def picture(self, m):
        """The plan, lit as it is, as a texture."""
        key = id(m)
        if key not in self.art:
            if len(self.art) > 12:
                for art, _ in self.art.values():
                    art.delete()
                self.art.clear()
            s = m.site
            floor = np.array((38.0, 46, 74)) + np.array((150.0, 126, 78)) * (s.light[..., None] ** 1.3)
            out = np.where(s.low[..., None], floor * 0.6 + np.array((30.0, 18, 8)), floor)
            out = np.where(s.tall[..., None], np.array((86.0, 92, 112)), out)
            out = np.where((s.room_of < 0)[..., None], np.array((18.0, 21, 31)), out)
            inner = s.wall & (s.room_of >= 0)
            out = np.where(inner[..., None], np.array((150.0, 156, 176)), out)
            out = np.clip(out, 0, 255).astype(np.uint8).repeat(3, 0).repeat(3, 1)
            self.art[key] = scene.Texture(np.ascontiguousarray(out), mipmaps=False), m
        return self.art[key][0]

    def round(self, n):
        """Guard n's round: [[x, z], ...], by hand or as it came."""
        own = self.spec["guards"][n].get("round")
        if own:
            return own
        return [[x, z] for x, z, *_ in self.m.guards[n].route] if self.m and n < len(self.m.guards) else []

    def by_hand(self, n):
        """Has guard n's round laid out by hand, just as it is."""
        g = self.spec["guards"][n]
        if not g.get("round"):
            g["round"] = [[round(x, 1), round(z, 1)] for x, z in self.round(n)]
        return g["round"]

    def room_at(self, x, z):
        s = self.m.site
        if not (s.x0 <= x < s.x0 + s.w * S.CELL and s.z0 <= z < s.z0 + s.h * S.CELL):
            return None
        i, j = s.cell(x, z)
        k = int(s.room_of[j, i])
        return k if k in s.rooms else None

    def room_name(self, k):
        return s["kind"].replace("_", " ") if (s := self.m.site.rooms.get(k)) else "a room"

    # ---- the view
    def _words_at(self, dl, p, words, c=(1, 1, 1)):
        w, h = imgui.calc_text_size(words)
        dl.add_text((p[0] - w / 2 + 1, p[1] - h / 2 + 1), col(0, 0, 0, 0.9), words)
        dl.add_text((p[0] - w / 2, p[1] - h / 2), col(*c), words)

    def draw(self, f):
        dl, k = imgui.get_background_draw_list(), self.ed.pad.scale
        dl.add_rect_filled((self.ed.panel_w, 0), (f.width, f.height), col(0.07, 0.08, 0.12))
        m, spec = self.made(), self.spec
        if m is None:
            return
        s = m.site
        x1, z1 = s.x0 + s.w * S.CELL, s.z0 + s.h * S.CELL
        if self.scale is None:
            self.fit(f, s.x0, s.z0, x1, z1, 0.96)
        dl.add_image(self.picture(m).id, self.px(f, s.x0, s.z0), self.px(f, x1, z1), (0, 0), (1, 1))
        if self.picked and self.picked[0] == "room" and self.picked[1] in s.rooms:
            a, b, c, d = s.rooms[self.picked[1]]["rect"]
            dl.add_rect(self.px(f, a, b), self.px(f, c, d), col(1, 1, 1), 0.0, 2 * k)
        for i, r in s.rooms.items():
            a, b, c, d = r["rect"]
            name = self.room_name(i)
            if imgui.calc_text_size(name)[0] < (c - a) * self.scale * 1.1:
                self._words_at(dl, self.px(f, (a + c) / 2, b + (d - b) * 0.25), name, (0.72, 0.76, 0.88))
        for d in s.doors:
            p = self.px(f, d.x, d.z)
            c = {"key": (1, 0.7, 0.3), "card": (0.4, 0.8, 1)}.get(d.lock, (0.55, 0.42, 0.30))
            if d.way_out:
                c = (0.35, 1, 0.55) if d is s.way_in else (0.30, 0.60, 0.40)
            dl.add_circle_filled(p, (6 if d.way_out else 4) * k, col(*c))
            if d is s.way_in:
                self._words_at(dl, (p[0], p[1] + 14 * k), "in", (0.5, 1, 0.65))
        for t in s.of("beam"):
            a, b, c, d = t.line
            dl.add_line(self.px(f, a, b), self.px(f, c, d), col(1, 0.25, 0.2), 2.5 * k)
        for t in s.of("vent"):                          # which vent leads where
            other = s.things[t.other] if getattr(t, "other", None) is not None else None
            if other is not None and other.id > t.id:
                dl.add_line(self.px(f, t.x, t.z), self.px(f, other.x, other.z), col(0.7, 0.7, 0.8, 0.35), 1.5 * k)
        for t in s.things:
            p = self.px(f, t.x, t.z)
            if t.kind == "camera":
                a, far, *_ = s.fan(t.x, t.z, t.yaw, t.half + t.sweep, t.reach, 9)
                pts = [p] + [self.px(f, t.x + math.sin(q) * d, t.z + math.cos(q) * d) for q, d in zip(a, far)]
                for one, two in zip(pts[1:], pts[2:]):
                    dl.add_triangle_filled(p, one, two, col(1, 0.4, 0.3, 0.16))
                dl.add_circle_filled(p, 5 * k, col(1, 0.4, 0.3))
            elif t in m.tasks:
                dl.add_circle_filled(p, 8 * k, col(1, 0.82, 0.30))
                dl.add_circle(p, 8 * k, col(0, 0, 0, 0.7), 24, 1.5 * k)
                self._words_at(dl, (p[0], p[1] - 16 * k), t.label, (1, 0.88, 0.5))
            elif t.kind in PLACED:
                c, letter = PLACED[t.kind]
                dl.add_circle_filled(p, (6 if letter else 4) * k, col(*c, 0.9))
                if letter:
                    self._words_at(dl, p, letter)
        for n, g in enumerate(spec["guards"]):
            way = self.round(n)
            if not way:
                continue
            c = ROUTES[n % len(ROUTES)]
            pts = [self.px(f, x, z) for x, z in way]
            for one, two in zip(pts, pts[1:] + pts[:1] * (len(pts) > 2)):
                dl.add_line(one, two, col(*c, 0.45), 2 * k)
            for i, p in enumerate(pts):
                dl.add_circle_filled(p, (9 if i == 0 else 5) * k, col(*c))
                if self.picked == ("guard", n, i):
                    dl.add_circle(p, (12 if i == 0 else 8) * k, col(1, 1, 1), 24, 2 * k)
            self._words_at(dl, pts[0], str(n + 1), (0.05, 0.05, 0.08))

    def overlay(self, f):
        self._begin_overlay(f)
        spec, m = self.spec, self.m
        wrong = stealth.problems(spec)
        if not wrong:
            imgui.push_text_wrap_pos(300 * self.ed.pad.scale)
            imgui.text_wrapped(stealth.words(spec))
            imgui.pop_text_wrap_pos()
        if m is None:
            imgui.text_disabled("Finding the plans...")
        else:
            n = max(1, round(stealth.least_time(m) / 60))
            imgui.text_disabled(f"About {n} minute{'s' * (n > 1)}, if all goes well")
            if self.picked is None:
                imgui.text_disabled("Drag a guard's round. Tap a room or a green door.")
            elif self.picked[0] == "guard" and self.picked[1] < len(spec["guards"]):
                self._guard(*self.picked[1:])
            elif self.picked[0] == "room" and self.picked[1] in m.site.rooms:
                self._room(self.picked[1])
            elif self.picked[0] == "door":
                imgui.separator_text("A way out")
                if spec["door"] != self.picked[1] and imgui.button("Come in here"):
                    spec["door"] = self.picked[1]
        wrong = wrong or self.wrong or [self.error or self.worker.error]
        if wrong[0]:
            imgui.text_colored((1, 0.6, 0.4, 1), wrong[0][:70])
        imgui.end()

    def _guard(self, n, i):
        g = self.spec["guards"][n]
        imgui.separator_text(f"{n + 1}: {stealth.GUARDS[g['kind']]}")
        way = self.round(n)
        imgui.text_disabled(f"Place {i + 1} of {len(way)} on the round" if g.get("round") else
                            "A round of their own choosing")
        if len(way) < stealth.MOST_ROUND and imgui.button("Another place after it"):
            way = self.by_hand(n)
            i = min(i, len(way) - 1)
            (x, z), (x1, z1) = way[i], way[(i + 1) % len(way)]
            if len(way) == 1:
                x1, z1 = x + 2.0, z
            x, z = self.m.site.nearest((x + x1) / 2, (z + z1) / 2, self.m.site.main, 12.0)
            way.insert(i + 1, [round(x, 1), round(z, 1)])
            self.picked = "guard", n, i + 1
        imgui.same_line()
        if len(way) > 1 and imgui.button("Take it out"):
            self.by_hand(n).pop(i)
            self.picked = "guard", n, 0
        if g.get("round") and imgui.button("Put it back as it came"):
            g["round"] = None
            self.picked = None

    def _room(self, k):
        spec, m = self.spec, self.m
        imgui.separator_text(self.room_name(k).capitalize())
        if k in m.site.on:
            lit = spec["lamps"].get(str(k), m.site.on[k])
            changed, lit = imgui.checkbox("The light's on", bool(lit))
            if changed:
                spec["lamps"][str(k)] = lit
        if isinstance(spec["cameras"], int):
            watched = [t.room for t in m.site.of("camera")]
        else:
            watched = list(spec["cameras"])
        changed, on = imgui.checkbox("A camera watches it", k in watched)
        if changed and (not on or len(watched) < stealth.MOST["cameras"]):
            spec["cameras"] = [q for q in watched if q != k] + [k] * on
        for n, t in enumerate(spec["tasks"]):
            if m.tasks[n].room == k if n < len(m.tasks) else False:
                imgui.text(f"{(t.get('label') or 'Something').capitalize()} is here")
                if t.get("room") is not None:
                    imgui.same_line()
                    if imgui.button(f"Anywhere##t{n}"):
                        t["room"] = None
            elif imgui.button(f"Put {t.get('label') or 'something'} here##t{n}"):
                t["room"] = k
        if m.site.reached(k):
            for n, g in enumerate(spec["guards"]):
                if n:
                    imgui.same_line()
                else:
                    imgui.text("On the round of")
                    imgui.same_line()
                if imgui.button(f"{n + 1}##round") and len(self.round(n)) < stealth.MOST_ROUND:
                    x, z = m.site.middle(k)
                    self.by_hand(n).append([round(x, 1), round(z, 1)])

    # ---- touch
    def press(self, x, y):
        if self.m is None:
            return False
        near, got = 20 * self.ed.pad.scale / self.scale, []
        for n in range(len(self.spec["guards"])):
            got += [(math.hypot(x - a, y - b), n, i, a, b) for i, (a, b) in enumerate(self.round(n))]
        if not got or min(got)[0] > near:
            return False
        _, n, i, a, b = min(got)
        self.picked, self.grab = ("guard", n, i), (x - a, y - b)
        return True

    def drag(self, x, y):
        _, n, i = self.picked
        x, z = x - self.grab[0], y - self.grab[1]
        s = self.m.site
        k = self.room_at(x, z)
        if k is None or not s.reached(k):
            return
        x, z = s.nearest(x, z, s.main, 3.0)
        self.by_hand(n)[i] = [round(x, 2), round(z, 2)]

    def release(self, x, y, tap):
        if self.held or not tap or self.m is None:
            return
        near = 20 * self.ed.pad.scale / self.scale
        outs = [(math.hypot(d.x - x, d.z - y), d.id) for d in self.m.site.doors if d.way_out]
        if outs and min(outs)[0] < near:
            self.picked = "door", min(outs)[1]
            return
        k = self.room_at(x, y)
        self.picked = None if k is None else ("room", k)

    # ---- the panel
    def game_fields(self):
        _ = self.spec
        st = self.st
        imgui.separator_text("Stealth")
        _, st["unlock"] = imgui.checkbox("Each job opens the next", bool(st["unlock"]))
        _, st["talk"] = imgui.checkbox("People talk", bool(st["talk"]))
        _, st["who"] = imgui.input_text("Who you are", st["who"])
        _, st["voice"] = combo("Voice", st["voice"], ["woman", "man"], ["Higher", "Lower"])
        _, st["hero"] = combo("Dressed in", st["hero"], list(HEROES), list(HEROES.values()))
        self._words()

    def _set_place(self, spec, place, house=1):
        """Another building, with nothing of the last one's left."""
        spec.update(place=place, house=house, door=None, lamps={})
        if not isinstance(spec["cameras"], int):
            spec["cameras"] = len(spec["cameras"])
        for q in spec["tasks"]:
            q["room"] = None
        for q in spec["guards"]:
            q["round"] = None
        self.picked = self.m = None

    def stage_fields(self, spec):
        places = list(stealth.PLACES)
        changed, place = combo("In", spec["place"], places, list(stealth.PLACES.values()))
        if changed and place != spec["place"]:
            self._set_place(spec, place)
        changed, n = imgui.input_int("Which one", int(spec["house"]))
        if changed and n != spec["house"]:
            self._set_place(spec, spec["place"], max(1, n))
        _, spec["called"] = imgui.input_text("Called", spec["called"])
        self._tasks(spec)
        self._guards(spec)
        self._building(spec)
        self._satchel(spec)
        imgui.separator_text("How it goes")
        _, n = imgui.input_int("Minutes (0: any)", int(spec["limit"]))
        spec["limit"] = min(stealth.MOST_TIME, max(0, n))
        _, spec["ghost"] = imgui.checkbox("Being seen loses it", bool(spec["ghost"]))
        _, spec["second"] = imgui.checkbox("Caught, you can go back a little", bool(spec["second"]))
        _, spec["level"] = combo("The watch", spec["level"], list(LEVELS), list(LEVELS.values()))
        _, spec["seed"] = imgui.input_int("Seed", int(spec["seed"]))
        _, spec["intro"] = imgui.input_text("Opening words", spec["intro"])

    def _tasks(self, spec):
        imgui.separator_text("What's to be done")
        gone, do = None, list(stealth.DOING)
        for n, t in enumerate(spec["tasks"]):
            imgui.push_id(n)
            _, t["label"] = imgui.input_text("What", t.get("label", ""))
            _, t["do"] = combo("How", t.get("do", "take"), do, list(stealth.DOING.values()))
            if t["do"] != "copy":
                items = list(stealth.ITEMS)
                _, t["item"] = combo("Looks like", t.get("item") or "cup", items)
            if (len(spec["tasks"]) > 1 or spec["friend"]) and imgui.button("Leave that out"):
                gone = n
            imgui.separator()
            imgui.pop_id()
        if gone is not None:
            spec["tasks"].pop(gone)
        if len(spec["tasks"]) < stealth.MOST["tasks"] and imgui.button("Another thing to do"):
            spec["tasks"].append({"do": "take", "label": "the ring", "item": "ring", "room": None})
        changed, on = imgui.checkbox("Bring somebody out", bool(spec["friend"]))
        if changed:
            spec["friend"] = "an old friend" if on else ""
            if not on and not spec["tasks"]:
                spec["tasks"].append({"do": "take", "label": "the cup", "item": "cup", "room": None})
        if spec["friend"]:
            _, who = imgui.input_text("Who##friend", spec["friend"])
            spec["friend"] = who or "somebody"
            _, spec["pal"] = combo("They look like", spec["pal"], list(PALS), list(PALS.values()))

    def _guards(self, spec):
        imgui.separator_text("Who's about")
        gone, kinds = None, list(stealth.GUARDS)
        for n, g in enumerate(spec["guards"]):
            imgui.push_id(100 + n)
            _, g["kind"] = combo(str(n + 1), g["kind"], kinds, list(stealth.GUARDS.values()))
            imgui.same_line()
            if imgui.button("x"):
                gone = n
            imgui.pop_id()
        if gone is not None:
            spec["guards"].pop(gone)
            self.picked = None
        if len(spec["guards"]) < stealth.MOST["guards"] and imgui.button("Somebody else"):
            spec["guards"].append({"kind": "watch", "round": None})

    def _building(self, spec):
        if not imgui.collapsing_header("The building"):
            return
        if isinstance(spec["cameras"], int):
            _, spec["cameras"] = imgui.slider_int("Cameras", spec["cameras"], 0, stealth.MOST["cameras"])
        else:
            imgui.text(f"Cameras: {len(spec['cameras'])}, where you said")
        for name, words in (("beams", "Light beams"), ("locks", "Locked doors"), ("vents", "Air vents"),
                            ("lockers", "Lockers")):
            _, spec[name] = imgui.slider_int(words, int(spec[name]), 0, stealth.MOST[name])
        _, on = imgui.checkbox("The last door wants a card", bool(spec["cards"]))
        spec["cards"] = int(on)
        _, n = imgui.slider_float("Side doors", float(spec["side_doors"]), 0.0, 1.0, "%.1f")
        spec["side_doors"] = round(n, 1)
        _, n = imgui.slider_float("Dark rooms", float(spec["dark"]), 0.0, 1.0, "%.1f")
        spec["dark"] = round(n, 1)
        imgui.text("Little things to find")
        for name, (label, _, _) in S.LOOT.items():
            changed, on = imgui.checkbox(f"{label.capitalize()}##loot", name in spec["loot"])
            if changed:
                spec["loot"] = [q for q in spec["loot"] if q != name] + [name] * on

    def _satchel(self, spec):
        if not imgui.collapsing_header("The satchel"):
            return
        for name, q in S.GADGETS.items():
            _, n = imgui.slider_int(q["title"], int(spec["kit"].get(name, 0)), 0, q["most"] + 2)
            if n != spec["kit"].get(name, 0):
                spec["kit"] = {k: v for k, v in {**spec["kit"], name: n}.items() if v > 0}
        for name, q in S.UPGRADES.items():
            if name == "satchel":                       # (there's no shop to fill it from)
                continue
            changed, on = imgui.checkbox(q["title"], name in spec["skills"])
            if imgui.is_item_hovered():
                imgui.set_tooltip(q["about"])
            if changed:
                spec["skills"] = [k for k in spec["skills"] if k != name] + [name] * on
